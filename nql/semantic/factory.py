"""Backend selection / auto-detection."""
from __future__ import annotations

from typing import Dict, List, Optional

from .base import EmbeddingBackend
from .lexical import LexicalBackend

# Order used by "auto": prefer accurate-but-light, fall back to lexical.
# The heavy ``transformer`` (torch) backend is intentionally NOT auto-selected;
# request it explicitly with backend="transformer" to keep the default light.
_AUTO_ORDER = ["model2vec", "fastembed", "lexical"]


def _construct(name: str) -> Optional[EmbeddingBackend]:
    name = name.lower()
    if name == "lexical":
        return LexicalBackend()
    if name == "model2vec":
        from .vector import Model2VecBackend
        return Model2VecBackend()
    if name == "fastembed":
        from .vector import FastEmbedBackend
        return FastEmbedBackend()
    if name == "transformer":
        from .vector import TransformerBackend
        return TransformerBackend()
    if name == "llm":
        # LLM re-ranks on top of the best available local backend.
        from .llm_rerank import LLMRerankBackend
        base = get_backend("auto")
        return LLMRerankBackend(base=base)
    return None


def get_backend(name: str = "auto") -> EmbeddingBackend:
    """Return a usable backend, always falling back to lexical.

    ``name="auto"`` picks the most capable backend that is actually installed
    and loadable, guaranteeing the engine works even fully offline.
    """
    name = (name or "auto").lower()
    if name != "auto":
        backend = _construct(name)
        if backend is not None and backend.available():
            return backend
        # Explicit choice unavailable -> degrade gracefully to lexical.
        return LexicalBackend()

    for candidate in _AUTO_ORDER:
        backend = _construct(candidate)
        if backend is not None and backend.available():
            return backend
    return LexicalBackend()


def available_backends() -> Dict[str, bool]:
    """Diagnostics: which backends can load right now."""
    status: Dict[str, bool] = {}
    for name in ["lexical", "model2vec", "fastembed", "transformer", "llm"]:
        try:
            backend = _construct(name)
            status[name] = bool(backend and backend.available())
        except Exception:
            status[name] = False
    return status
