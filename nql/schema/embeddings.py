"""Semantic schema search.

Thin wrapper around the pluggable backend layer (:mod:`nql.semantic`). Keeps the
historical ``index_schema`` / ``search`` API so the rest of the engine is
backend-agnostic. Defaults to a fully offline lexical backend and degrades
gracefully if a heavier backend fails to load.
"""
from __future__ import annotations

from typing import List, Dict, Any, Tuple

from nql.semantic import get_backend
from nql.semantic.lexical import LexicalBackend


class SemanticEmbeddings:
    def __init__(self, backend: str = "auto", **_legacy):
        # ``backend`` may be a name ("auto"/"lexical"/...) or a backend instance.
        if isinstance(backend, str):
            self.backend = get_backend(backend)
        else:
            self.backend = backend
        self._indexed = False

    @property
    def backend_name(self) -> str:
        return getattr(self.backend, "name", "unknown")

    def index_schema(self, schema_elements: List[Dict[str, Any]]) -> None:
        try:
            self.backend.index(schema_elements)
        except Exception:
            # Never let an optional backend break startup; fall back to lexical.
            self.backend = LexicalBackend()
            self.backend.index(schema_elements)
        self._indexed = True

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.5
    ) -> List[Tuple[Dict[str, Any], float]]:
        if not self._indexed:
            return []
        try:
            return self.backend.search(query, top_k=top_k, threshold=threshold)
        except Exception:
            return []
