"""Run capability-organized benchmarks (cross-schema)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from nql import NQL, Config

from evaluation._utils import load_corpus, sql_matches
from evaluation.metrics.diagnostics import confidence_calibrated
from evaluation.runners.registry import CORPORA, load_registry

CAPABILITIES_ROOT = Path(__file__).resolve().parent.parent / "capabilities"


@dataclass
class CapabilityQueryResult:
    capability: str
    suite: str
    schema: str
    question: str
    kind: str
    passed: bool
    sql: str
    error: Optional[str]
    confidence: float = 0.0


@dataclass
class CapabilitySuiteResult:
    capability: str
    suite: str
    total: int
    correct: int
    optional_skipped: int
    accuracy: float
    failures: List[CapabilityQueryResult] = field(default_factory=list)


@dataclass
class CapabilityReport:
    suites: List[CapabilitySuiteResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(s.total for s in self.suites)

    @property
    def correct(self) -> int:
        return sum(s.correct for s in self.suites)

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    def by_capability(self) -> Dict[str, Dict[str, int]]:
        out: Dict[str, Dict[str, int]] = {}
        for s in self.suites:
            out.setdefault(s.capability, {"total": 0, "correct": 0})
            out[s.capability]["total"] += s.total
            out[s.capability]["correct"] += s.correct
        return out

    def format_table(self) -> str:
        lines = [
            "",
            "Capability Benchmark:",
            "",
            f"{'Capability':<16} {'Suite':<16} {'Score':>8}  {'(n)':>10}",
            "-" * 54,
        ]
        for s in self.suites:
            pct = f"{100 * s.accuracy:.1f}%" if s.total else "n/a"
            lines.append(f"{s.capability:<16} {s.suite:<16} {pct:>8}  ({s.correct}/{s.total})")
        lines.append("-" * 54)
        lines.append(f"{'TOTAL':<16} {'':<16} {100 * self.accuracy:>7.1f}%  ({self.correct}/{self.total})")
        lines.append("")
        lines.append("By capability:")
        for cap, bucket in sorted(self.by_capability().items()):
            pct = 100 * bucket["correct"] / bucket["total"] if bucket["total"] else 0
            lines.append(f"  {cap:<20} {pct:>6.1f}%  ({bucket['correct']}/{bucket['total']})")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall": {
                "total": self.total,
                "correct": self.correct,
                "accuracy": round(self.accuracy, 4),
            },
            "by_capability": {
                k: {
                    "total": v["total"],
                    "correct": v["correct"],
                    "accuracy": round(v["correct"] / v["total"], 4) if v["total"] else 0,
                }
                for k, v in self.by_capability().items()
            },
            "suites": [
                {
                    "capability": s.capability,
                    "suite": s.suite,
                    "total": s.total,
                    "correct": s.correct,
                    "accuracy": round(s.accuracy, 4),
                    "failures": [
                        {"schema": f.schema, "question": f.question, "sql": f.sql, "kind": f.kind}
                        for f in s.failures
                    ],
                }
                for s in self.suites
            ],
        }


def discover_capability_files(root: Path = CAPABILITIES_ROOT) -> List[tuple[str, str, Path]]:
    """Return (capability, suite_name, path) for each JSON file."""
    found: List[tuple[str, str, Path]] = []
    if not root.exists():
        return found
    for cap_dir in sorted(root.iterdir()):
        if not cap_dir.is_dir() or cap_dir.name.startswith("_"):
            continue
        for path in sorted(cap_dir.glob("*.json")):
            found.append((cap_dir.name, path.stem, path))
    return found


def _get_nql(schema: str, work_dir: Path, backend: str, cache: Dict[str, NQL]) -> NQL:
    if schema not in cache:
        load_registry()
        if schema not in CORPORA:
            raise ValueError(f"Unknown schema '{schema}'. Registered: {list(CORPORA.keys())}")
        db_path = work_dir / f"cap_{schema}.db"
        db_url = CORPORA[schema]["build"](db_path)
        cfg = Config(semantic_backend=backend, enable_cache=False, enable_explain=False)
        cache[schema] = NQL(db_url, config=cfg)
    return cache[schema]


def run_suite(
    capability: str,
    suite: str,
    path: Path,
    work_dir: Path,
    backend: str = "lexical",
    nql_cache: Optional[Dict[str, NQL]] = None,
) -> CapabilitySuiteResult:
    queries = load_corpus(path)
    cache = nql_cache if nql_cache is not None else {}
    correct = optional_skipped = 0
    failures: List[CapabilityQueryResult] = []
    scored = 0

    for q in queries:
        if q.get("optional"):
            optional_skipped += 1
            continue
        schema = q["schema"]
        question = q["question"]
        kind = q.get("kind", "positive")
        expect_error = q.get("expect_error", False)

        nql = _get_nql(schema, work_dir, backend, cache)
        resp = nql.ask(question, execute=False)
        has_clarification = resp.clarification is not None

        if expect_error:
            passed = resp.error is not None or has_clarification or not resp.sql
        else:
            passed = (
                resp.error is None
                and not has_clarification
                and sql_matches(
                    resp.sql,
                    expected=q.get("expected_sql"),
                    expect_contains=q.get("expect_contains"),
                    expect_not_contains=q.get("expect_not_contains"),
                )
            )

        scored += 1
        if passed:
            correct += 1
        else:
            failures.append(CapabilityQueryResult(
                capability=capability, suite=suite, schema=schema,
                question=question, kind=kind, passed=False,
                sql=resp.sql or "", error=resp.error, confidence=resp.confidence,
            ))

        confidence_calibrated(passed, resp.confidence, expect_error)

    return CapabilitySuiteResult(
        capability=capability,
        suite=suite,
        total=scored,
        correct=correct,
        optional_skipped=optional_skipped,
        accuracy=(correct / scored) if scored else 0.0,
        failures=failures,
    )


def run_all(
    work_dir: Path,
    backend: str = "lexical",
    capabilities: Optional[List[str]] = None,
) -> CapabilityReport:
    work_dir.mkdir(parents=True, exist_ok=True)
    report = CapabilityReport()
    nql_cache: Dict[str, NQL] = {}

    for capability, suite, path in discover_capability_files():
        if capabilities and capability not in capabilities:
            continue
        report.suites.append(run_suite(capability, suite, path, work_dir, backend, nql_cache))
    return report
