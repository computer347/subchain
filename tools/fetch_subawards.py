"""Drive the resumable USAspending sub-award bulk downloads for the given fiscal years. Safe to rerun."""
import sys
import time

from subchain.usaspending import step_subawards_fy

years = [int(y) for y in sys.argv[1:]]
for fy in years:
    errors = 0
    while True:
        try:
            r = step_subawards_fy(fy, max_wait_s=300)
        except Exception as e:  # visible; retry a few times (job file is removed on server-side failure), then stop
            errors += 1
            print(f"{time.strftime('%H:%M:%S')} FY{fy}: ERROR {errors}/20 {e}", flush=True)
            if errors >= 20:
                raise
            time.sleep(120)  # a new bulk job takes ~20 min to generate; re-submits get dropped until it is ready
            continue
        print(f"{time.strftime('%H:%M:%S')} FY{fy}: {r}", flush=True)
        if r == "done":
            break
print("ALL DONE", flush=True)
