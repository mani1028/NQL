"""Backward-compatible entry point: ``python -m evaluation.report``."""
from evaluation.reports.report import main

if __name__ == "__main__":
    raise SystemExit(main())
