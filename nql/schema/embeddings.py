from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import os
from typing import List, Dict, Any, Tuple

class SemanticEmbeddings:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2", cache_dir: str = ".cache/embeddings"):
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.model = None
        self._cache = {}
        
    def _load_model(self):
        if self.model is None:
            # Phase 4: Lazy loading to save RAM until actually needed
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_name, cache_folder=self.cache_dir)
            
    def index_schema(self, schema_elements: List[Dict[str, Any]]):
        """Indexes schema elements (tables, columns, sample values)."""
        self._load_model()
        
        texts_to_embed = []
        self._cache['elements'] = schema_elements
        
        for el in schema_elements:
            # We want to embed the name, and optionally context
            text = el.get('name', '')
            if el.get('type') == 'value':
                text = f"{el.get('column')} {text}"
            texts_to_embed.append(text)
            
        if texts_to_embed:
            self._cache['embeddings'] = self.model.encode(texts_to_embed, convert_to_numpy=True)
        else:
            self._cache['embeddings'] = np.array([])
            
    def search(self, query: str, top_k: int = 5, threshold: float = 0.5) -> List[Tuple[Dict[str, Any], float]]:
        """Searches for schema elements matching the query."""
        if not self._cache.get('embeddings', []).any():
            return []
            
        self._load_model()
        query_embedding = self.model.encode([query], convert_to_numpy=True)
        
        similarities = cosine_similarity(query_embedding, self._cache['embeddings'])[0]
        
        results = []
        for idx in np.argsort(similarities)[::-1]:
            score = similarities[idx]
            if score >= threshold:
                results.append((self._cache['elements'][idx], float(score)))
                if len(results) >= top_k:
                    break
                    
        return results
