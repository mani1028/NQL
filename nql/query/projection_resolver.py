from typing import List, Dict, Any, Optional, Tuple
from nql.models import MatchResult

class ProjectionResolver:
    """
    Dedicated resolver for projections (SELECT columns).
    Resolves intents like "show names", "show emails".
    """
    
    # Generic concepts to embed or resolve. 
    # This should ideally be powered by semantic embeddings in the future.
    
    def resolve(self, table: str, concept: str, schema_elements: List[Dict[str, Any]], embeddings_engine=None) -> List[Tuple[str, float]]:
        """
        Returns ranked list of column candidates for a given concept in a table.
        Example: resolve("students", "name", ...) -> [("student_name", 0.96), ("father_name", 0.8)]
        """
        candidates = []
        target_aliases = [concept.lower()]
        
        table_cols = [el for el in schema_elements if el['type'] == 'column' and el['table'] == table]
        
        # 1. Try embeddings if available
        if embeddings_engine:
            # We can use the semantic search directly on the columns of this table
            results = embeddings_engine.search(concept, top_k=5)
            for res, score in results:
                if res['table'] == table and res['type'] == 'column':
                    candidates.append((res['column'], score))
        
        # 2. Fallback to lexical/alias matching
        if not candidates:
            for col in table_cols:
                col_name = col['column'].lower()
                score = 0.0
                if col_name == concept.lower():
                    score = 1.0
                elif col_name in target_aliases:
                    score = 0.9
                elif any(alias in col_name for alias in target_aliases):
                    score = 0.8
                
                if score > 0:
                    candidates.append((col['column'], score))
                    
        # Rank by score descending
        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates
