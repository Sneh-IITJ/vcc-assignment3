import multiprocessing
import time
import os

TARGET_UTIL = 0.75  # 75%

def cpu_worker():
    while True:
        start = time.time()
        
        # Busy loop (consume CPU)
        while (time.time() - start) < TARGET_UTIL:
            pass
        
        # Sleep (release CPU)
        time.sleep(1 - TARGET_UTIL)

if __name__ == "__main__":
    num_cores = multiprocessing.cpu_count()
    print(f"Using {num_cores} CPU cores")

    processes = []

    for _ in range(num_cores):
        p = multiprocessing.Process(target=cpu_worker)
        p.start()
        processes.append(p)

    try:
        for p in processes:
            p.join()
    except KeyboardInterrupt:
        print("\nStopping CPU load...")
        for p in processes:
            p.terminate()