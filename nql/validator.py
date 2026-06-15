import re
from typing import List
from .models import QueryPlan, DatabaseSchema

class SQLValidator:
    """Ensures only SELECT queries are ever executed and validates schema references."""
    
    # Patterns that indicate a destructive or unauthorized query (from nqlchat)
    BLOCKED_PATTERNS = [
        r"\bINSERT\b", r"\bUPDATE\b", r"\bDELETE\b", r"\bDROP\b", r"\bALTER\b",
        r"\bTRUNCATE\b", r"\bCREATE\b", r"\bEXEC\b", r"\bEXECUTE\b", r"\bDECLARE\b",
        r"\bSP_\b", r"\bXP_\b", r"--", r"/\*.*?\*/", r"\bSLEEP\s*\(",
        r"\bWAITFOR\b", r"\bBENCHMARK\s*\(", r"\bLOAD_FILE\s*\(", r"\bINTO\s+OUTFILE\b"
    ]
    BLOCKED_RE = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in BLOCKED_PATTERNS]

    def __init__(self, schema: DatabaseSchema):
        self.schema = schema
        self.valid_tables = set(t.name for t in schema.tables)
        self.valid_columns = {t.name: set(c.name for c in t.columns) for t in schema.tables}

    def validate(self, sql: str, plan: QueryPlan) -> List[str]:
        errors = []
        if not sql or not sql.strip():
            return ["Empty query generated."]

        sql_upper = sql.upper().strip()
        
        # 1. Structural Safety
        if not (sql_upper.startswith("SELECT") or sql_upper.startswith("WITH") or sql_upper.startswith("EXPLAIN")):
            errors.append("Only SELECT queries are allowed.")

        # 2. Blocked Pattern Scan
        for pattern, compiled in zip(self.BLOCKED_PATTERNS, self.BLOCKED_RE):
            if compiled.search(sql):
                errors.append(f"Dangerous SQL pattern detected: {pattern.strip(r'\\b').strip()}")
                
        # 3. Schema Validation
        for t in plan.tables:
            if t not in self.valid_tables:
                errors.append(f"Invalid table reference: {t}")
                
        for sc in plan.select_columns:
            table = sc.get('table')
            column = sc.get('column')
            if table in self.valid_tables and column != "*":
                if column not in self.valid_columns.get(table, set()):
                    errors.append(f"Invalid column reference: {table}.{column}")
                    
        for f in plan.filters:
            if f.table in self.valid_tables:
                if f.column not in self.valid_columns.get(f.table, set()):
                    errors.append(f"Invalid column in filter: {f.table}.{f.column}")

        # 4. Syntax Sanity
        if sql.count('(') != sql.count(')'):
            errors.append("Unbalanced parentheses in generated SQL.")
        if (sql.count("'") % 2) != 0:
            errors.append("Unbalanced quotes in generated SQL.")
            
        return errors
