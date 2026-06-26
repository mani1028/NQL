"""Compare semantic backends on the same query corpus.

Usage::

    python -m evaluation.reports.backend_compare
    python -m evaluation.reports.backend_compare --json compare.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional

from nql.semantic.factory import available_backends

from evaluation.runners.accuracy import run_all
from evaluation.runners.latency import measure_corpus
from evaluation.runners.memory import measure_corpus as measure_memory
from evaluation.runners.registry import CORPORA, load_registry

# Backends to benchmark when installed.
CANDIDATE_BACKENDS = ["lexical", "model2vec", "fastembed", "transformer", "llm"]


def _backends_to_run(requested: Optional[List[str]] = None) -> List[str]:
    installed = available_backends()
    names = requested or CANDIDATE_BACKENDS
    out: List[str] = []
    for name in names:
        if name == "lexical" or installed.get(name):
            out.append(name)
    return out or ["lexical"]


def compare(
    work_dir: Path,
    backends: Optional[List[str]] = None,
    corpora: Optional[List[str]] = None,
) -> List[Dict]:
    load_registry()
    names = backends or _backends_to_run()
    rows: List[Dict] = []

    for backend in names:
        t0 = time.perf_counter()
        results = run_all(work_dir, backend=backend, corpora=corpora)
        cold_s = time.perf_counter() - t0

        total_q = sum(r.total for r in results)
        total_ok = sum(r.correct for r in results)
        accuracy = total_ok / total_q if total_q else 0.0

        # Latency/memory on first corpus as representative sample
        sample = results[0].name if results else None
        p50 = peak_mb = 0.0
        if sample:
            db_url = f"sqlite:///{work_dir / f'{sample}.db'}"
            lat = measure_corpus(sample, db_url, CORPORA[sample]["queries"], backend=backend)
            mem = measure_memory(sample, db_url, CORPORA[sample]["queries"], backend=backend)
            p50 = lat.p50_ms
            peak_mb = mem.peak_mb

        rows.append({
            "backend": backend,
            "accuracy": round(accuracy, 4),
            "accuracy_pct": f"{100 * accuracy:.1f}%",
            "queries": total_q,
            "correct": total_ok,
            "p50_ms": round(p50, 2),
            "peak_mb": round(peak_mb, 1),
            "cold_import_s": round(cold_s, 3),
            "external": backend == "llm",
        })
    return rows


def format_table(rows: List[Dict]) -> str:
    lines = [
        "",
        "Backend comparison (same corpus):",
        "",
        f"{'Backend':<14} {'Accuracy':>9} {'P50':>8} {'Peak RAM':>10} {'Cold':>8}",
        "-" * 55,
    ]
    for r in rows:
        ram = "External" if r.get("external") else f"{r['peak_mb']:.1f} MB"
        p50 = "—" if r.get("external") and r["p50_ms"] == 0 else f"{r['p50_ms']:.1f} ms"
        lines.append(
            f"{r['backend']:<14} {r['accuracy_pct']:>9} {p50:>8} {ram:>10} {r['cold_import_s']:>6.2f}s"
        )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compare NQL semantic backends")
    parser.add_argument("--backend", action="append", dest="backends", help="Backend to include (repeatable)")
    parser.add_argument("--corpus", action="append", dest="corpora", help="Limit to corpus (repeatable)")
    parser.add_argument("--json", type=str, help="Write JSON comparison")
    parser.add_argument("--work-dir", type=str, default="", help="Directory for temp SQLite DBs")
    args = parser.parse_args(argv)

    installed = available_backends()
    print("Installed backends:", {k: v for k, v in installed.items() if v})

    work_dir = Path(args.work_dir) if args.work_dir else Path(tempfile.mkdtemp(prefix="nql_bench_"))
    rows = compare(work_dir, backends=args.backends, corpora=args.corpora)
    print(format_table(rows))

    if args.json:
        Path(args.json).write_text(json.dumps({"backends": rows}, indent=2), encoding="utf-8")
        print(f"\nJSON written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
