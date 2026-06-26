"""Base contract for semantic backends."""
from __future__ import annotations

from typing import List, Dict, Any, Tuple, Optional

SemanticElement = Dict[str, Any]
"""A schema element: {"type": "table"|"column"|"value", "table": str,
"column": Optional[str], "name": str, ...}."""


class EmbeddingBackend:
    """Abstract semantic backend.

    A backend is given a flat list of schema elements via :meth:`index` and must
    be able to return the best matching elements for a free-text query via
    :meth:`search`.

    Backends MUST degrade gracefully: if their optional dependency is missing or
    a model cannot be loaded, :meth:`available` should return ``False`` so the
    factory can fall back to the lexical backend.
    """

    name: str = "base"
    #: Rough idle RAM cost in MB once warmed up. Used for diagnostics.
    ram_estimate_mb: int = 0

    def available(self) -> bool:  # pragma: no cover - trivial
        return True

    def index(self, elements: List[SemanticElement]) -> None:
        raise NotImplementedError

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.0
    ) -> List[Tuple[SemanticElement, float]]:
        """Return ``[(element, score)]`` ranked by descending score (0..1)."""
        raise NotImplementedError

    # Optional hook used by the LLM re-ranker; default is a no-op passthrough.
    def rerank(
        self,
        query: str,
        candidates: List[Tuple[SemanticElement, float]],
    ) -> List[Tuple[SemanticElement, float]]:
        return candidates
