import sys

USAGE = """usage: subchain <command>
  skeleton   Jan-Mar 2016 sample (placebos only)
  all        explore + validation, FY2015-FY2023 (placebos only; sealed test set refused)
  prices     fetch prices the last run listed as needed (rate-limited, resumable)"""


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "skeleton":
        from subchain.pipeline import skeleton
        skeleton()
    elif cmd == "all":
        from subchain.pipeline import all_dev
        all_dev()
    elif cmd == "prices":
        from subchain.prices import fetch_needed
        print(fetch_needed())
    else:
        print(USAGE)
        sys.exit(0 if cmd == "help" else 2)
