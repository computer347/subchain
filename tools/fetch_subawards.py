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
            print(f"{time.strftime('%H:%M:%S')} FY{fy}: ERROR {errors}/8 {e}", flush=True)
            if errors >= 8:
                raise
            time.sleep(120)  # USAspending drops connections in bursts
            continue
        print(f"{time.strftime('%H:%M:%S')} FY{fy}: {r}", flush=True)
        if r == "done":
            break
print("ALL DONE", flush=True)
