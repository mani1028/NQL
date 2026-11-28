from rapidfuzz import process, fuzz
from .models import DatabaseSchema, MatchResult
from typing import Dict, List
import re

class SemanticMatcher:
    def __init__(self, schema: DatabaseSchema, threshold: float = 75.0, data_profile: Dict = None,
                 synonyms: Dict = None):
        self.schema = schema
        self.threshold = threshold
        self.data_profile = data_profile or {}
        # Optional plugin-provided synonyms: {canonical_concept: [variants...]}.
        self.synonyms = synonyms or {}
        self.elements = self._build_element_list()
        self._element_names = [element["name"] for element in self.elements]
        

    def _build_element_list(self):
        elements = []
        for table in self.schema.tables:
            # Add table name and its aliases
            for alias in dict.fromkeys([table.name, *table.aliases]):
                elements.append({"name": alias.lower(), "type": "table", "table": table.name, "column": None, "exact_match": table.name.lower() == alias.lower()})
            for col in table.columns:
                # Add column name and its aliases
                for alias in dict.fromkeys([col.name, *col.aliases]):
                    elements.append({"name": alias.lower(), "type": "column", "table": table.name, "column": col.name, "exact_match": col.name.lower() == alias.lower()})
                
                # Add sampled data values as synonyms for the column
                if table.name in self.data_profile and col.name in self.data_profile[table.name]:
                    for val in self.data_profile[table.name][col.name]:
                        elements.append({"name": str(val).lower(), "type": "value", "table": table.name, "column": col.name, "exact_match": False, "value": val})

        # Inject plugin synonyms: each variant points at the same target as the
        # element whose name equals the canonical concept (table OR column).
        if self.synonyms:
            by_name: Dict[str, Dict] = {}
            for el in elements:
                by_name.setdefault(el["name"], el)
            extra = []
            for canonical, variants in self.synonyms.items():
                target = by_name.get(canonical.lower())
                if not target:
                    continue
                for variant in variants:
                    extra.append({"name": str(variant).lower(), "type": target["type"],
                                  "table": target["table"], "column": target["column"],
                                  "exact_match": False})
            elements.extend(extra)
        return elements

    def _get_ngrams(self, tokens: List[str], n: int) -> List[str]:
        return [" ".join(tokens[i:i+n]) for i in range(len(tokens)-n+1)]

    STOP_WORDS = {
        "no", "need", "only", "just", "show", "display", "give", "please",
        "can", "you", "me", "the", "a", "an", "all", "of", "in", "at", "for",
        "with", "on", "about", "your", "what", "which", "who", "whom", "whose",
        "is", "are", "was", "were", "be", "been", "am", "do", "does", "did",
        "how", "why", "when", "where", "this", "that", "these", "those", "it",
        "its", "will", "would", "can", "could", "should", "have", "has", "had",
        "and", "or", "to", "by", "as", "like", "today", "tomorrow", "yesterday",
        "from", "into", "out", "up", "down", "i", "we", "they", "he", "she",
        "my", "our", "their", "his", "her", "get", "list", "find", "tell",
    }

    def match(self, question: str) -> List[MatchResult]:
        tokens = re.findall(r'\b\w+\b', question.lower())
        results = []
        
        element_names = self._element_names
        
        phrases = []
        for n in range(1, 4):
            phrases.extend(self._get_ngrams(tokens, n))
            
        for phrase in phrases:
            p_low = phrase.lower()
            if p_low in self.STOP_WORDS: continue
            if len(phrase) < 2 and p_low not in ["id"]: continue
            # Short tokens (<=3 chars) are only allowed to match a schema element
            # EXACTLY — prevents "is" fuzzily matching "id"/"city"/"status".
            short_token = len(p_low) <= 3
            
            # RC2: Handle basic pluralization/singularization for better matching
            alt_phrase = p_low + 's' if not p_low.endswith('s') else p_low.rstrip('s')


            matches = process.extract(phrase, element_names, scorer=fuzz.WRatio, limit=25)
            
            # Add alt_phrase matches if any
            if alt_phrase != p_low:
                alt_matches = process.extract(alt_phrase, element_names, scorer=fuzz.WRatio, limit=10)
                matches.extend(alt_matches)

            for match_name, score, idx in matches:
                if score >= self.threshold:
                    el = self.elements[idx]

                    # Guard: short tokens must match an element name exactly.
                    if short_token and p_low != match_name and alt_phrase != match_name:
                        continue
                    
                    # RC2-V2: Multi-Factor Boosting
                    # 1. Base Type Bias (Tables are more important targets than columns)
                    if el['type'] == 'table':
                        score += 30 
                    else:
                        score += 5 # Mild column bias
                    
                    # 2. Perfect Word Match (Exact token match)
                    if p_low == match_name or alt_phrase == match_name:
                        score += 20
                    
                    # 3. Exact Schema Match (Match against real name, not just alias)
                    if el.get('exact_match'):
                        score += 10
                        
                    # 4. Multi-word phrase boost
                    if " " in phrase:
                        score += 5
                    
                    results.append(MatchResult(
                        token=phrase,
                        table=el['table'],
                        column=el['column'],
                        score=min(score, 150.0), # Allow overflow for ranking, but cap high
                        type=el['type'] if el['type'] != 'value' else 'column',
                        reason=f"Matched '{phrase}' to {el['type']} '{match_name}'"
                    ))

        # Sort and deduplicate
        results.sort(key=lambda x: x.score, reverse=True)
        unique_results = {}
        for r in results:
            # Key now includes the token to allow different phrases matching same col (needed for ranking)
            key = (r.token, r.table, r.column)
            if key not in unique_results or r.score > unique_results[key].score:
                unique_results[key] = r
                
        return list(unique_results.values())
