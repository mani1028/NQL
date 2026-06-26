"""Latency measurement."""
from __future__ import annotations

import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Union

from nql import NQL, Config

from evaluation._utils import load_corpus


@dataclass
class LatencyResult:
    corpus: str
    p50_ms: float
    p95_ms: float
    max_ms: float
    samples: int


def measure_corpus(
    name: str,
    db_url: str,
    queries_path: Union[str, Path],
    backend: str = "lexical",
) -> LatencyResult:
    cfg = Config(semantic_backend=backend, enable_cache=False, enable_explain=False)
    nql = NQL(db_url, config=cfg)
    queries = load_corpus(Path(queries_path))
    times: List[float] = []
    for q in queries:
        if q.get("optional"):
            continue
        t0 = time.perf_counter()
        nql.ask(q["question"], execute=False)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    p95_idx = min(int(len(times) * 0.95), len(times) - 1) if times else 0
    return LatencyResult(
        corpus=name,
        p50_ms=statistics.median(times) if times else 0.0,
        p95_ms=times[p95_idx] if times else 0.0,
        max_ms=max(times) if times else 0.0,
        samples=len(times),
    )
