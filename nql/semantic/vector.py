"""Vector (embedding) semantic backends.

All three optional embedding backends share the same cosine-similarity search
core and only differ in how they turn text into vectors. Every import of a heavy
dependency is lazy and guarded so that the mere presence of this module never
forces torch/onnx into memory.
"""
from __future__ import annotations

from typing import List, Tuple, Optional

from .base import EmbeddingBackend, SemanticElement
from .lexical import _normalize


class _VectorBackend(EmbeddingBackend):
    """Shared cosine-similarity machinery for embedding backends."""

    name = "vector"
    ram_estimate_mb = 100
    #: Importable module(s) that must be installed for this backend to work.
    requires = ()

    def __init__(self) -> None:
        self._elements: List[SemanticElement] = []
        self._matrix = None  # np.ndarray (n, d), L2-normalized
        self._np = None

    # --- subclasses implement these two ---------------------------------
    def _load(self) -> bool:
        """Load the underlying model. Return False if unavailable."""
        raise NotImplementedError

    def _encode(self, texts: List[str]):
        """Return an (n, d) float32 numpy array of embeddings."""
        raise NotImplementedError

    # --------------------------------------------------------------------
    def available(self) -> bool:
        """Cheap availability check via importlib — never imports heavy deps."""
        import importlib.util

        if importlib.util.find_spec("numpy") is None:
            return False
        for mod in self.requires:
            if importlib.util.find_spec(mod) is None:
                return False
        return True

    def index(self, elements: List[SemanticElement]) -> None:
        import numpy as np

        self._np = np
        self._elements = elements
        if not elements:
            self._matrix = np.zeros((0, 1), dtype="float32")
            return
        texts = [_normalize(el.get("name", "")) or " " for el in elements]
        vecs = self._encode(texts).astype("float32")
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self._matrix = vecs / norms

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.0
    ) -> List[Tuple[SemanticElement, float]]:
        if self._matrix is None or len(self._elements) == 0:
            return []
        np = self._np
        q = self._encode([_normalize(query) or " "]).astype("float32")
        qn = np.linalg.norm(q, axis=1, keepdims=True)
        qn[qn == 0] = 1.0
        q = q / qn
        sims = (self._matrix @ q[0])
        order = np.argsort(sims)[::-1][:top_k]
        out: List[Tuple[SemanticElement, float]] = []
        for idx in order:
            score = float(sims[idx])
            if score >= threshold:
                out.append((self._elements[int(idx)], score))
        return out


class Model2VecBackend(_VectorBackend):
    """Static distilled embeddings. numpy-only at inference, no torch.

    Install: ``pip install nql[semantic]`` (model2vec).
    """

    name = "model2vec"
    ram_estimate_mb = 30
    requires = ("model2vec",)

    def __init__(self, model_name: str = "minishlab/potion-base-8M") -> None:
        super().__init__()
        self.model_name = model_name
        self._model = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        try:
            from model2vec import StaticModel
        except Exception:
            return False
        self._model = StaticModel.from_pretrained(self.model_name)
        return True

    def _encode(self, texts: List[str]):
        self._load()
        return self._model.encode(texts)


class FastEmbedBackend(_VectorBackend):
    """ONNX quantized embeddings via fastembed.

    Install: ``pip install nql[onnx]`` (fastembed).
    """

    name = "fastembed"
    ram_estimate_mb = 150
    requires = ("fastembed",)

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        super().__init__()
        self.model_name = model_name
        self._model = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        try:
            from fastembed import TextEmbedding
        except Exception:
            return False
        self._model = TextEmbedding(model_name=self.model_name)
        return True

    def _encode(self, texts: List[str]):
        import numpy as np

        self._load()
        return np.array(list(self._model.embed(texts)))


class TransformerBackend(_VectorBackend):
    """sentence-transformers / torch embeddings (heavy, most accurate locally).

    Install: ``pip install nql[torch]``.
    """

    name = "transformer"
    ram_estimate_mb = 500
    requires = ("sentence_transformers",)

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        super().__init__()
        self.model_name = model_name
        self._model = None

    def _load(self) -> bool:
        if self._model is not None:
            return True
        try:
            from sentence_transformers import SentenceTransformer
        except Exception:
            return False
        self._model = SentenceTransformer(self.model_name)
        return True

    def _encode(self, texts: List[str]):
        self._load()
        return self._model.encode(texts, convert_to_numpy=True)
