import sys


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "skeleton":
        from subchain.pipeline import skeleton
        skeleton()
    else:
        print("usage: subchain skeleton   (Phase 1: Jan-Mar 2016 sample, placebo only)")
        sys.exit(0 if cmd == "help" else 2)
