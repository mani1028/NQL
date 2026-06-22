def detect_primary_entity(query, schema, embeddings_engine=None):
    """
    Returns the main table user is asking about
    """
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
