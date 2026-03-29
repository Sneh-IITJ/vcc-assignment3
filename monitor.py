import json
import os
import subprocess
import sys
import time
from pathlib import Path

THRESHOLD = 75.0
cloud_vm_triggered = False
_gcp_service_account_activated = False

# Default: JSON key next to this script (copy from gcp-service-account-key.json.example).
# Override with absolute path: export GCP_SERVICE_ACCOUNT_KEY=/path/to/key.json
# Or: export GOOGLE_APPLICATION_CREDENTIALS=/path/to/key.json
DEFAULT_KEY_FILE = Path(__file__).resolve().parent / "gcp-service-account-key.json"


def resolve_service_account_key_path():
    for env_name in ("GCP_SERVICE_ACCOUNT_KEY", "GOOGLE_APPLICATION_CREDENTIALS"):
        raw = os.environ.get(env_name)
        if raw:
            p = Path(raw).expanduser().resolve()
            if p.is_file():
                return p
    if DEFAULT_KEY_FILE.is_file():
        return DEFAULT_KEY_FILE
    return None


def project_id_from_key_file(key_path: Path):
    with open(key_path, encoding="utf-8") as f:
        data = json.load(f)
    pid = data.get("project_id")
    return pid if isinstance(pid, str) and pid.strip() else None


def ensure_gcp_service_account(key_path: Path):
    global _gcp_service_account_activated
    if _gcp_service_account_activated:
        return
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(key_path)
    subprocess.run(
        [
            "gcloud",
            "auth",
            "activate-service-account",
            f"--key-file={key_path}",
        ],
        check=True,
    )
    _gcp_service_account_activated = True


def run_burst_vm(project_id: str | None):
    cmd = ["gcloud"]
    if project_id:
        cmd.append(f"--project={project_id}")
    cmd.extend(
        [
            "compute",
            "instances",
            "create",
            "burst-vm-1",
            "--machine-type=e2-micro",
            "--zone=us-central1-a",
        ]
    )
    subprocess.run(cmd, check=True)


def get_cpu_usage_darwin():
    output = subprocess.check_output(
        ["top", "-l", "1", "-n", "0"]
    ).decode()

    for line in output.split("\n"):
        if "CPU usage" in line:
            # Example: "CPU usage: 7.23% user, 5.12% sys, 87.65% idle"
            idle = float(line.split("idle")[0].split(",")[-1].strip().replace("%", ""))
            return 100 - idle

    return 0.0


def get_cpu_usage_linux():
    """CPU busy % from aggregate line in /proc/stat (Linux, e.g. Ubuntu)."""

    def read_aggregate():
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("cpu "):
                    parts = line.split()
                    times = [int(p) for p in parts[1:]]
                    idle = times[3]
                    total = sum(times)
                    return idle, total
        return 0, 0

    idle1, total1 = read_aggregate()
    time.sleep(0.15)
    idle2, total2 = read_aggregate()
    idle_delta = idle2 - idle1
    total_delta = total2 - total1
    if total_delta <= 0:
        return 0.0
    return 100.0 * (1.0 - idle_delta / total_delta)


def get_cpu_usage():
    if sys.platform == "darwin":
        return get_cpu_usage_darwin()
    if sys.platform.startswith("linux"):
        return get_cpu_usage_linux()
    raise RuntimeError(
        f"Unsupported platform: {sys.platform}. "
        "Use macOS (darwin) or Linux (e.g. Ubuntu)."
    )


print("🚀 Starting local VM Resource Monitoring...")

try:
    while True:
        cpu_usage = get_cpu_usage()
        print(f"Current CPU Usage: {cpu_usage:.2f}%")

        if cpu_usage > THRESHOLD and not cloud_vm_triggered:
            print("⚠️ CPU threshold exceeded. Triggering GCP VM...\n")

            key_path = resolve_service_account_key_path()
            if not key_path:
                print(
                    "No GCP service account key found. Add your JSON key as:\n"
                    f"  {DEFAULT_KEY_FILE}\n"
                    "or set GCP_SERVICE_ACCOUNT_KEY or GOOGLE_APPLICATION_CREDENTIALS "
                    "to the key file path. See gcp-service-account-key.json.example\n"
                )
            else:
                try:
                    ensure_gcp_service_account(key_path)
                    pid = project_id_from_key_file(key_path)
                    run_burst_vm(pid)
                except (subprocess.CalledProcessError, OSError, json.JSONDecodeError) as e:
                    print(f"GCP burst failed: {e}")

            cloud_vm_triggered = True

        time.sleep(2)

except KeyboardInterrupt:
    print("\nMonitoring stopped.")