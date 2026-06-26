"""Dataset registry — auto-discovers corpora under evaluation/datasets/."""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any, Callable, Dict, List

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "datasets"

CORPORA: Dict[str, Dict[str, Any]] = {}


def _get_build_fn(name: str) -> Callable[[Path], str]:
    mod = importlib.import_module(f"evaluation.datasets.{name}.build")
    return mod.build


def _register(name: str) -> None:
    CORPORA[name] = {
        "build": _get_build_fn(name),
        "queries": DATASETS / name / "queries.json",
        "schema_dir": DATASETS / name,
    }


def load_registry() -> None:
    if CORPORA:
        return
    for path in sorted(DATASETS.iterdir()):
        if not path.is_dir() or path.name.startswith("_"):
            continue
        if (path / "build.py").exists() and (path / "queries.json").exists():
            _register(path.name)


def list_corpora() -> List[str]:
    load_registry()
    return list(CORPORA.keys())
