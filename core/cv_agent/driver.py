"""core/cv_agent/driver.py — one graph segment of an application run (spec 054, T028).

Skeleton so `core.tasks.command_for` resolves (the module-reference guard checks it). The real
driver arrives with its tests in T027/T028; until then it refuses to run.
"""
import sys


def main(argv=None) -> int:
    print("cv driver: not implemented yet", file=sys.stderr)
    return 70


if __name__ == "__main__":
    sys.exit(main())
