import re

with open('nql/ml_planner.py', 'r') as f:
    content = f.read()

imports = "from nql.query.projection_resolver import ProjectionResolver\n"
content = imports + content

# Rewrite _semantic_column_resolver
new_resolver = """
    def _semantic_column_resolver(self, table: str, concept: str, matches: List[MatchResult], question: str) -> Optional[str]:
        resolver = ProjectionResolver()
        # Convert matches back to schema elements format for the resolver
        schema_elements = [{"type": m.type, "table": m.table, "column": m.column} for m in matches]
        candidates = resolver.resolve(table, concept, schema_elements)
        if candidates:
            return candidates[0][0] # Return the top candidate column name
        return None
"""

content = re.sub(r'    def _semantic_column_resolver\(.*?return None\n', new_resolver, content, flags=re.DOTALL)

with open('nql/ml_planner.py', 'w') as f:
    f.write(content)

