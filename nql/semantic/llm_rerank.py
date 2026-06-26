"""Optional LLM re-ranking backend.

This backend never generates SQL. It only re-orders the schema-element
candidates produced by a deterministic base backend, borrowing an LLM's language
understanding for disambiguation while keeping SQL generation fully
deterministic and safe.

Works with any OpenAI-compatible chat endpoint (OpenAI, Ollama, vLLM, LM Studio,
...). Install: ``pip install nql[llm]`` (httpx).
"""
from __future__ import annotations

import json
import os
from typing import List, Tuple, Optional

from .base import EmbeddingBackend, SemanticElement


class LLMRerankBackend(EmbeddingBackend):
    name = "llm"
    ram_estimate_mb = 0

    def __init__(
        self,
        base: EmbeddingBackend,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini",
        candidate_pool: int = 12,
    ) -> None:
        self.base = base
        self.endpoint = endpoint or os.environ.get(
            "NQL_LLM_ENDPOINT", "https://api.openai.com/v1/chat/completions"
        )
        self.api_key = api_key or os.environ.get("NQL_LLM_API_KEY") or os.environ.get(
            "OPENAI_API_KEY"
        )
        self.model = model
        self.candidate_pool = candidate_pool

    def available(self) -> bool:
        try:
            import httpx  # noqa: F401
        except Exception:
            return False
        return bool(self.api_key) and self.base.available()

    def index(self, elements: List[SemanticElement]) -> None:
        self.base.index(elements)

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.0
    ) -> List[Tuple[SemanticElement, float]]:
        candidates = self.base.search(query, top_k=self.candidate_pool, threshold=0.0)
        if not candidates:
            return []
        try:
            reranked = self._rerank_via_llm(query, candidates)
        except Exception:
            reranked = candidates
        return [(el, s) for el, s in reranked if s >= threshold][:top_k]

    def _rerank_via_llm(
        self, query: str, candidates: List[Tuple[SemanticElement, float]]
    ) -> List[Tuple[SemanticElement, float]]:
        import httpx

        listing = [
            {"i": i, "name": el.get("name"), "type": el.get("type"),
             "table": el.get("table"), "column": el.get("column")}
            for i, (el, _) in enumerate(candidates)
        ]
        prompt = (
            "You map a user's data request to database schema elements. "
            "Given the request and a list of candidate schema elements, return a "
            "JSON array of candidate indices ordered from most to least relevant. "
            "Only output JSON.\n\n"
            f"Request: {query}\nCandidates: {json.dumps(listing)}"
        )
        resp = httpx.post(
            self.endpoint,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            },
            timeout=20,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        start, end = content.find("["), content.rfind("]")
        order = json.loads(content[start : end + 1])
        ranked: List[Tuple[SemanticElement, float]] = []
        n = len(order)
        for rank, idx in enumerate(order):
            if 0 <= idx < len(candidates):
                ranked.append((candidates[idx][0], 1.0 - rank / max(n, 1)))
        return ranked or candidates
