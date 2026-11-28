"""Generate evaluation reports and optional CI gate.

Usage::

    python -m evaluation.report
    python -m evaluation.report --corpus chinook --corpus school
    python -m evaluation.report --ci --min-accuracy 0.85
    python -m evaluation.report --json results.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from evaluation.metrics.diagnostics import DiagnosticReport
from evaluation.runners.accuracy import CorpusResult, run_all
from evaluation.runners.latency import measure_corpus
from evaluation.runners.memory import measure_corpus as measure_memory
from evaluation.runners.registry import CORPORA, load_registry


CATEGORY_LABELS = {
    "entity": "Entity",
    "projection": "Projection",
    "filter": "Filters",
    "join": "Joins",
    "aggregate": "Aggregations",
    "antijoin": "Anti-joins",
    "limit": "Limits",
    "sort": "Sorting",
}


def _pct(correct: int, total: int) -> str:
    return f"{100 * correct / total:.1f}%" if total else "n/a"


def _category_breakdown(result: CorpusResult) -> str:
    lines = ["", "Planning breakdown:"]
    for key, label in CATEGORY_LABELS.items():
        bucket = result.by_category.get(key, {"total": 0, "correct": 0})
        if bucket["total"]:
            lines.append(
                f"  {label:14} {_pct(bucket['correct'], bucket['total'])} "
                f"({bucket['correct']}/{bucket['total']})"
            )
    return "\n".join(lines)


def format_corpus_report(result: CorpusResult) -> str:
    lines = [
        f"Database: {result.name}",
        "",
        f"Queries:     {result.total}",
        f"Correct:     {result.correct}",
        f"Accuracy:    {_pct(result.correct, result.total)}",
        f"Clarify:     {result.clarifications}",
        f"Optional:    {result.optional_skipped} (excluded from score)",
    ]
    lines.append(_category_breakdown(result))
    lines.append(result.diagnostics.format_table())
    if result.failures:
        lines.append("")
        lines.append("Failures:")
        for f in result.failures[:10]:
            lines.append(f"  ✗ {f.question}")
            lines.append(f"    SQL: {f.sql[:80] or '(empty)'}")
            if f.error:
                lines.append(f"    Error: {f.error}")
            if f.clarification:
                lines.append("    Clarification returned")
    return "\n".join(lines)


def _merged_diagnostics(results: List[CorpusResult]) -> DiagnosticReport:
    merged = DiagnosticReport()
    for r in results:
        merged.merge(r.diagnostics)
    return merged


def format_summary(results: List[CorpusResult]) -> str:
    total_q = sum(r.total for r in results)
    total_ok = sum(r.correct for r in results)
    merged = _merged_diagnostics(results)
    lines = [
        "=" * 60,
        "NQL Evaluation Summary",
        "=" * 60,
        f"Corpora:   {len(results)}",
        f"Queries:   {total_q}",
        f"Correct:   {total_ok}",
        f"Accuracy:  {_pct(total_ok, total_q)}",
        "=" * 60,
    ]
    for r in results:
        lines.append(f"  {r.name:12} {_pct(r.correct, r.total):>8}  ({r.correct}/{r.total})")
    lines.append("=" * 60)
    lines.append(merged.format_table())
    return "\n".join(lines)


def _load_ci_thresholds(path: Optional[Path] = None) -> dict:
    p = path or Path(__file__).resolve().parent.parent / "ci" / "thresholds.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NQL evaluation report")
    parser.add_argument("--corpus", action="append", dest="corpora", help="Run specific corpus (repeatable)")
    parser.add_argument("--backend", default="lexical", help="Semantic backend (default: lexical)")
    parser.add_argument("--ci", action="store_true", help="CI mode: exit 1 if accuracy below threshold")
    parser.add_argument("--min-accuracy", type=float, default=0.85, help="Minimum overall accuracy for --ci")
    parser.add_argument("--json", type=str, help="Write JSON results to file")
    parser.add_argument("--work-dir", type=str, default="", help="Directory for temp SQLite DBs")
    parser.add_argument("--execute", action="store_true", help="also run generated SELECTs on the seeded corpora")
    args = parser.parse_args(argv)

    work_dir = Path(args.work_dir) if args.work_dir else Path(tempfile.mkdtemp(prefix="nql_eval_"))
    results = run_all(work_dir, backend=args.backend, corpora=args.corpora, execute=args.execute)

    for r in results:
        print(format_corpus_report(r))
        print("-" * 60)

        load_registry()
        db_path = work_dir / f"{r.name}.db"
        db_url = f"sqlite:///{db_path}"
        lat = measure_corpus(r.name, db_url, CORPORA[r.name]["queries"], backend=args.backend)
        mem = measure_memory(r.name, db_url, CORPORA[r.name]["queries"], backend=args.backend)
        print(f"Latency P50: {lat.p50_ms:.2f}ms  P95: {lat.p95_ms:.2f}ms  Peak heap: {mem.peak_mb:.1f}MB")
        print("-" * 60)

    print(format_summary(results))

    overall = sum(r.correct for r in results) / max(sum(r.total for r in results), 1)
    merged = _merged_diagnostics(results)

    payload = {
        "backend": args.backend,
        "executed": args.execute,
        "overall_accuracy": round(overall, 4),
        "diagnostics": merged.to_dict(),
        "corpora": [
            {
                "name": r.name,
                "total": r.total,
                "correct": r.correct,
                "accuracy": round(r.accuracy, 4),
                "by_category": r.by_category,
                "diagnostics": r.diagnostics.to_dict(),
                "failures": [{"question": f.question, "sql": f.sql} for f in r.failures],
            }
            for r in results
        ],
    }
    if args.json:
        Path(args.json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nJSON written to {args.json}")

    if args.ci and overall < args.min_accuracy:
        print(f"\nCI FAIL: accuracy {overall:.1%} < {args.min_accuracy:.1%}", file=sys.stderr)
        return 1
    if args.ci:
        print(f"\nCI PASS: accuracy {overall:.1%} >= {args.min_accuracy:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
