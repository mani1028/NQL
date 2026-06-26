"""Lexical (no-ML) semantic backend.

Uses token-aware fuzzy matching (rapidfuzz) over schema element names. This is
the default backend: fully offline, no downloads, negligible RAM. It is
surprisingly strong on well-named schemas and acts as the universal fallback for
every other backend.
"""
from __future__ import annotations

from typing import List, Tuple

from rapidfuzz import fuzz

from .base import EmbeddingBackend, SemanticElement


def _normalize(text: str) -> str:
    return " ".join(text.lower().replace("_", " ").split())


class LexicalBackend(EmbeddingBackend):
    name = "lexical"
    ram_estimate_mb = 0

    def __init__(self) -> None:
        self._elements: List[SemanticElement] = []
        self._names: List[str] = []

    def available(self) -> bool:
        return True

    def index(self, elements: List[SemanticElement]) -> None:
        self._elements = elements
        self._names = [_normalize(el.get("name", "")) for el in elements]

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.0
    ) -> List[Tuple[SemanticElement, float]]:
        if not self._elements:
            return []
        q = _normalize(query)
        if not q:
            return []
        scored: List[Tuple[SemanticElement, float]] = []
        for el, name in zip(self._elements, self._names):
            if not name:
                continue
            # token_set_ratio handles word-order and partial overlaps well.
            score = fuzz.token_set_ratio(q, name) / 100.0
            # Bonus for exact / substring containment.
            if q == name:
                score = 1.0
            elif q in name or name in q:
                score = max(score, 0.85)
            if score >= threshold:
                scored.append((el, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]
