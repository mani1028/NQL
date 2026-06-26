"""Capability benchmark report — answers 'how good is aggregation?' not just 'how good is Chinook?'

Usage::

    python -m evaluation.reports.capabilities
    python -m evaluation.reports.capabilities --capability aggregation
    python -m evaluation.reports.capabilities --json cap-results.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from evaluation.runners.capabilities import run_all


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="NQL capability benchmarks")
    parser.add_argument("--capability", action="append", dest="capabilities",
                        help="Run specific capability folder (repeatable)")
    parser.add_argument("--backend", default="lexical", help="Semantic backend")
    parser.add_argument("--json", type=str, help="Write JSON results")
    parser.add_argument("--work-dir", type=str, default="", help="Temp DB directory")
    parser.add_argument("--ci", action="store_true", help="Exit 1 if below min accuracy")
    parser.add_argument("--min-accuracy", type=float, default=0.75, help="CI floor")
    args = parser.parse_args(argv)

    work_dir = Path(args.work_dir) if args.work_dir else Path(tempfile.mkdtemp(prefix="nql_cap_"))
    report = run_all(work_dir, backend=args.backend, capabilities=args.capabilities)

    print("=" * 54)
    print("NQL Capability Benchmarks")
    print("=" * 54)
    print(report.format_table())

    if report.suites:
        print("\nFailures:")
        shown = 0
        for s in report.suites:
            for f in s.failures:
                if shown >= 15:
                    break
                print(f"  ✗ [{s.capability}/{s.suite}] ({f.schema}) {f.question}")
                print(f"    SQL: {f.sql[:80] or '(empty)'}")
                shown += 1

    if args.json:
        Path(args.json).write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
        print(f"\nJSON written to {args.json}")

    if args.ci and report.accuracy < args.min_accuracy:
        print(f"\nCI FAIL: capability accuracy {report.accuracy:.1%} < {args.min_accuracy:.1%}",
              file=sys.stderr)
        return 1
    if args.ci:
        print(f"\nCI PASS: capability accuracy {report.accuracy:.1%} >= {args.min_accuracy:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
