import re
from nql.text_utils import singularize, word_forms


def detect_primary_entity(query, schema, embeddings_engine=None):
    """Return the main table the user is asking about.

    Scoring favours an explicit name mention; ties are broken by EARLIEST
    position in the query (the subject is usually mentioned first) and then by
    larger row_count, so "students with pending fees" resolves to students
    rather than fees.
    """
    q = query.lower()
    candidates = []  # (score, -position, row_count, table_name)

    for table in schema.tables:
        table_name = table.name.lower()
        singular = singularize(table_name)
        forms = word_forms(table_name)

        score = 0
        position = len(q) + 1
        for needle in dict.fromkeys((table_name, singular, *sorted(forms))):
            match = re.search(r"\b" + re.escape(needle) + r"\b", q)
            if match:
                score += 10 if needle == table_name else 8
                position = min(position, match.start())

        if score > 0:
            candidates.append((score, -position, table.row_count or 0, table.name))

    if candidates:
        # Highest score, then earliest position, then largest table.
        candidates.sort(key=lambda c: (c[0], c[1], c[2]), reverse=True)
        return candidates[0][3]

    # Fallback to embeddings if no lexical match found.
    if embeddings_engine:
        results = embeddings_engine.search(query, top_k=3, threshold=0.4)
        for el, score in results:
            if el.get('type') == 'table':
                return el.get('table')

    return None
