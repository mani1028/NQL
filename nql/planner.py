from .models import QueryPlan, MatchResult, FilterCondition
from .graph import RelationshipGraph
from .matcher import SemanticMatcher
from typing import List, Set, Dict, Any, Tuple
import re

class QueryPlanner:
    def __init__(self, graph: RelationshipGraph):
        self.graph = graph

    def _get_compatible_value(self, table: str, column: str, value: str) -> Tuple[bool, Any]:
        """Centralized type-safety check. Ensures value matches column type."""
        col_info = next((c for t in self.graph.schema.tables if t.name == table for c in t.columns if c.name == column), None)
        if not col_info: return False, None
        
        type_up = col_info.type.upper()
        is_string_col = any(x in type_up for x in ["CHAR", "TEXT", "STRING", "UUID", "JSON"])
        is_numeric_col = any(x in type_up for x in ["INT", "SERIAL", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"])
        
        val_str = str(value).strip()
        is_alphanumeric = any(c.isalpha() for c in val_str)
        
        if is_alphanumeric and not is_string_col: return False, None
        if is_numeric_col and not is_alphanumeric:
            try: return True, float(val_str) if "." in val_str else int(val_str)
            except: return False, None
            
        return True, val_str

    def create_plan(self, matches: List[MatchResult], question: str) -> QueryPlan:
        if not matches:
            return QueryPlan(action="SELECT", select_columns=[], tables=[], joins=[], confidence_score=0.0)

        q_low = question.lower()
        matches_sorted = sorted(matches, key=lambda x: x.score, reverse=True)

        # 1. Resolve Target Table (Primary Subject)
        target_table = None
        for m in matches_sorted:
            if m.type == 'table':
                if m.reason and "Resolved code" in m.reason: continue
                token = m.token.lower()
                table = m.table.lower()
                if token == table or token == table.rstrip('s') or token + 's' == table:
                    target_table = m.table
                    break
        
        if not target_table:
            table_matches = [m for m in matches_sorted if m.type == 'table' and (not m.reason or "Resolved code" not in m.reason)]
            if table_matches: target_table = table_matches[0].table
            else: target_table = matches_sorted[0].table

        # 2. Detect Intent
        is_show_all = any(x in q_low for x in ["show all", "list all", "display all", "view all", "all schools", "all students"])
        
        intent = {
            "target_table": target_table,
            "projection": [],
            "filters": [],
            "required_tables": {target_table},
            "limit": None
        }

        # 3. Resolve Projection
        if is_show_all:
            intent["projection"].append({"table": target_table, "column": "*"})
        else:
            # Stage 1: Try to satisfy columns using target table
            for m in matches_sorted:
                if m.type == 'column' and m.table == target_table:
                    if m.token.lower() in SemanticMatcher.STOP_WORDS: continue
                    if m.score > 75:
                        if not any(p['column'] == m.column for p in intent["projection"]):
                            intent["projection"].append({"table": m.table, "column": m.column})
            
            # Stage 2: Join projection
            if not intent["projection"]:
                for m in matches_sorted:
                    if m.type == 'column' and m.table != target_table:
                        if m.score > 98:
                            intent["projection"].append({"table": m.table, "column": m.column})
                            intent["required_tables"].add(m.table)

        if not intent["projection"]:
            intent["projection"].append({"table": target_table, "column": "*"})

        # 4. Resolve Filters
        schema_tokens = {m.token.lower() for m in matches_sorted if m.score > 85}
        operators = {"above": ">", "greater than": ">", "more than": ">", ">": ">", "below": "<", "less than": "<", "<": "<", "equal to": "=", "is": "=", "=": "=", "not": "!="}

        for m in matches_sorted:
            if m.type == 'column':
                # Prefer target table
                if m.table != target_table:
                    if any(mx.table == target_table and mx.token == m.token for mx in matches_sorted): continue
                    if m.score < 95: continue
                
                pattern = rf"{m.token}\s*(?:{'|'.join(operators.keys())})?\s*([A-Za-z0-9-]+)"
                for val_match in re.finditer(pattern, q_low):
                    val_str = val_match.group(1)
                    val_low = val_str.lower()
                    if val_low in SemanticMatcher.STOP_WORDS or val_low in schema_tokens: continue
                    
                    is_comp, typed_val = self._get_compatible_value(m.table, m.column, val_str)
                    if not is_comp: continue
                    
                    op_found = "="
                    for op_text, op_sym in operators.items():
                        if op_text in q_low.split(m.token.lower())[-1][:20]:
                            op_found = op_sym
                            break
                    
                    if not any(f.table == m.table and f.column == m.column and f.value == typed_val for f in intent["filters"]):
                        intent["filters"].append(FilterCondition(table=m.table, column=m.column, operator=op_found, value=typed_val))
                        intent["required_tables"].add(m.table)

        # 5. Inject Contextual Filters
        for m in matches_sorted:
            if m.type == 'table' and m.reason and "Resolved code" in m.reason:
                for t_name in intent["required_tables"]:
                    col_name = next((c.name for t in self.graph.schema.tables if t.name == t_name for c in t.columns if 'school_id' in c.name.lower()), None)
                    if col_name:
                        if not any(f.table == t_name and f.column == col_name and f.value == m.token.upper() for f in intent["filters"]):
                            intent["filters"].append(FilterCondition(table=t_name, column=col_name, operator="=", value=m.token.upper()))

        # 6. Final Assembly
        limit_match = re.search(r'limit\s+(\d+)|top\s+(\d+)|first\s+(\d+)', q_low)
        if limit_match: intent["limit"] = int(next(g for g in limit_match.groups() if g is not None))

        joins = self.graph.get_joins_for_tables(intent["required_tables"])
        avg_match_score = sum(m.score for m in matches_sorted[:3]) / min(len(matches_sorted), 3)
        confidence = (avg_match_score / 100.0) * 0.7

        return QueryPlan(
            action="SELECT",
            select_columns=intent["projection"],
            tables=list(intent["required_tables"]),
            joins=joins,
            filters=intent["filters"],
            limit=intent["limit"],
            confidence_score=confidence
        )
