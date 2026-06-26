"""Pluggable semantic backends for NQL.

The semantic layer turns a natural-language concept into a ranked list of
schema elements (tables / columns / values). It is intentionally tiered so the
core package stays tiny and fully offline, while smarter (optional) backends can
be plugged in for higher accuracy.

Tiers:
    - ``lexical``     : rapidfuzz only. ~0 extra RAM, zero downloads. (default)
    - ``model2vec``   : static embeddings, numpy-only, no torch. (nql[semantic])
    - ``fastembed``   : ONNX quantized embeddings.               (nql[onnx])
    - ``transformer`` : sentence-transformers / torch.           (nql[torch])
    - ``llm``         : re-rank candidates via an LLM endpoint.   (nql[llm])
"""

from .base import EmbeddingBackend, SemanticElement
from .lexical import LexicalBackend
from .factory import get_backend, available_backends

__all__ = [
    "EmbeddingBackend",
    "SemanticElement",
    "LexicalBackend",
    "get_backend",
    "available_backends",
]
