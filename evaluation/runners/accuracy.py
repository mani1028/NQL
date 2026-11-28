"""Run labeled query corpora and collect results."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from nql import NQL, Config

from evaluation._utils import load_corpus, sql_matches
from evaluation.metrics.diagnostics import DiagnosticReport, confidence_calibrated
from evaluation.runners.registry import CORPORA, load_registry


@dataclass
class QueryResult:
    question: str
    category: str
    tags: List[str]
    passed: bool
    sql: str
    error: Optional[str]
    clarification: bool
    optional: bool
    confidence: float = 0.0


@dataclass
class CorpusResult:
    name: str
    total: int
    correct: int
    optional_skipped: int
    clarifications: int
    errors: int
    accuracy: float
    diagnostics: DiagnosticReport = field(default_factory=DiagnosticReport)
    by_category: Dict[str, Dict[str, int]] = field(default_factory=dict)
    failures: List[QueryResult] = field(default_factory=list)


def _bump(bucket: Dict[str, Dict[str, int]], key: str, passed: bool) -> None:
    bucket.setdefault(key, {"total": 0, "correct": 0})
    bucket[key]["total"] += 1
    if passed:
        bucket[key]["correct"] += 1


def evaluate_corpus(
    name: str,
    db_url: str,
    queries_path: Path,
    backend: str = "lexical",
    execute: bool = False,
) -> CorpusResult:
    cfg = Config(semantic_backend=backend, enable_cache=False, enable_explain=False)
    nql = NQL(db_url, config=cfg)
    queries = load_corpus(queries_path)

    diagnostics = DiagnosticReport()
    by_category: Dict[str, Dict[str, int]] = {}
    failures: List[QueryResult] = []
    correct = optional_skipped = clarifications = scored_total = 0

    for q in queries:
        question = q["question"]
        category = q.get("category", "unknown")
        tags = q.get("tags", [])
        optional = q.get("optional", False)
        expect_error = q.get("expect_error", False)

        resp = nql.ask(question, execute=execute)
        has_clarification = resp.clarification is not None

        if expect_error:
            passed = resp.error is not None or has_clarification or not resp.sql
        else:
            passed = resp.error is None and not has_clarification and sql_matches(
                resp.sql,
                expected=q.get("expected_sql"),
                expect_contains=q.get("expect_contains"),
                expect_not_contains=q.get("expect_not_contains"),
            )

        if optional:
            optional_skipped += 1
            continue

        scored_total += 1
        if has_clarification:
            clarifications += 1
        if passed:
            correct += 1
        else:
            failures.append(QueryResult(
                question=question, category=category, tags=tags, passed=False,
                sql=resp.sql or "", error=resp.error, clarification=has_clarification,
                optional=False, confidence=resp.confidence,
            ))

        _bump(by_category, category, passed)
        diagnostics.record(
            category=category,
            tags=tags,
            passed=passed,
            expect_error=expect_error,
            clarification=has_clarification,
            confidence_ok=confidence_calibrated(passed, resp.confidence, expect_error),
        )

    nql.close()
    return CorpusResult(
        name=name,
        total=scored_total,
        correct=correct,
        optional_skipped=optional_skipped,
        clarifications=clarifications,
        errors=sum(1 for f in failures if f.error),
        accuracy=(correct / scored_total) if scored_total else 0.0,
        diagnostics=diagnostics,
        by_category=by_category,
        failures=failures,
    )


def run_all(
    work_dir: Path,
    backend: str = "lexical",
    corpora: Optional[List[str]] = None,
    execute: bool = False,
) -> List[CorpusResult]:
    load_registry()
    work_dir.mkdir(parents=True, exist_ok=True)
    names = corpora or list(CORPORA.keys())
    results: List[CorpusResult] = []
    for name in names:
        if name not in CORPORA:
            raise ValueError(f"Unknown corpus: {name}. Available: {list(CORPORA.keys())}")
        db_path = work_dir / f"{name}.db"
        db_url = CORPORA[name]["build"](db_path)
        results.append(evaluate_corpus(name, db_url, CORPORA[name]["queries"], backend=backend, execute=execute))
    return results
