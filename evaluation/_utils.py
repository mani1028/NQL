"""Shared helpers for SQL comparison and corpus loading."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


def normalize_sql(sql: str) -> str:
    """Collapse whitespace and case for fuzzy SQL comparison."""
    if not sql:
        return ""
    s = sql.lower().strip().rstrip(";")
    s = re.sub(r"\s+", " ", s)
    return s


def sql_matches(
    generated: str,
    expected: Optional[str] = None,
    expect_contains: Optional[List[str]] = None,
    expect_not_contains: Optional[List[str]] = None,
) -> bool:
    """Flexible SQL correctness check."""
    gen = normalize_sql(generated)
    if not gen:
        return False

    if expect_not_contains:
        for fragment in expect_not_contains:
            if fragment.lower() in gen:
                return False

    if expect_contains:
        return all(f.lower() in gen for f in expect_contains)

    if expected:
        exp = normalize_sql(expected)
        if gen == exp:
            return True
        # Structural subset: expected fragments all present in generated SQL.
        tokens = re.findall(r"\b[\w.*()]+\b", exp)
        key_tokens = [t for t in tokens if t not in {"select", "from", "where", "limit", "100"}]
        return all(t in gen for t in key_tokens) if key_tokens else exp in gen

    return bool(gen)


def load_corpus(path: Path) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "queries" in data:
        return data["queries"]
    return data


def corpus_dir(name: str) -> Path:
    return Path(__file__).parent / name
