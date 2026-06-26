"""Peak memory measurement via tracemalloc."""
from __future__ import annotations

import tracemalloc
from dataclasses import dataclass
from pathlib import Path

from nql import NQL, Config

from evaluation._utils import load_corpus


@dataclass
class MemoryResult:
    corpus: str
    peak_mb: float


def measure_corpus(name: str, db_url: str, queries_path: Path, backend: str = "lexical") -> MemoryResult:
    cfg = Config(semantic_backend=backend, enable_cache=False, enable_explain=False)
    tracemalloc.start()
    nql = NQL(db_url, config=cfg)
    for q in load_corpus(queries_path):
        if not q.get("optional"):
            nql.ask(q["question"], execute=False)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return MemoryResult(corpus=name, peak_mb=peak / 1024 / 1024)
