import re

with open("nql/ml_planner.py", "r") as f:
    code = f.read()

# Fix target_table filtering
fix_filter = """        # Stop-word filter protection
        target_singular = target_table.rstrip('s').lower() if target_table else ""
        target_lower = target_table.lower() if target_table else ""
        
        for token in tokens:
            if token in PROJECTION_WORDS:
                projection_tokens.append(token)
                continue
            if token not in STOP_FILTER_VALUES and token != target_lower and token != target_singular:
                filter_tokens.append(token)"""

code = re.sub(r'        for token in tokens:.*?filter_tokens\.append\(token\)', fix_filter, code, flags=re.DOTALL)

# Fix primary entity detection to use embeddings
fix_entity = """        # FIX 1: Primary Entity Detection
        target_table = detect_primary_entity(question, self.graph.schema, getattr(self, 'embeddings_engine', None))"""

code = code.replace("        target_table = detect_primary_entity(question, self.graph.schema)", fix_entity)

with open("nql/ml_planner.py", "w") as f:
    f.write(code)


with open("nql/query/entity_detector.py", "r") as f:
    det_code = f.read()

new_det = """def detect_primary_entity(query, schema, embeddings_engine=None):
    \"\"\"
    Returns the main table user is asking about
    \"\"\"
    q = query.lower()
    scores = {}

    for table in schema.tables:
        score = 0
        table_name = table.name.lower()
        singular = table_name.rstrip("s")

        if table_name in q:
            score += 10
        if singular in q:
            score += 8

        scores[table.name] = score

    if not scores:
        return None

    best = max(scores.items(), key=lambda x: x[1])
    if best[1] > 0:
        return best[0]
        
    # Fallback to embeddings if no lexical match found
    if embeddings_engine:
        results = embeddings_engine.search(query, top_k=3, threshold=0.4)
        for el, score in results:
            if el.get('type') == 'table':
                return el.get('table')
                
    return None
"""

with open("nql/query/entity_detector.py", "w") as f:
    f.write(new_det)

