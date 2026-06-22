import re

with open("nql/models.py", "r") as f:
    models_content = f.read()

if "class QueryIntent(Enum):" not in models_content:
    enum_str = """
class QueryIntent(str, Enum):
    LIST = "list"
    PROJECTION = "projection"
    FILTER = "filter"
    AGGREGATE = "aggregate"
    COUNT = "count"
"""
    models_content = models_content.replace("class OutputMode", enum_str + "\nclass OutputMode")
    
    with open("nql/models.py", "w") as f:
        f.write(models_content)


new_planner_code = """from nql.query.projection_resolver import ProjectionResolver
from .matcher import SemanticMatcher
from .models import QueryPlan, MatchResult, FilterCondition, QueryIntent
from .graph import RelationshipGraph
from .date_resolver import DateResolver
from .ml.inference import MLInference
from nql.query.entity_detector import detect_primary_entity
from typing import List, Set, Optional, Any, Dict, Tuple
import re

PROJECTION_WORDS = {
    "name", "names", "email", "emails", "phone", "phones", 
    "address", "addresses", "id", "ids"
}

STOP_FILTER_VALUES = {
    "and", "or", "with", "show", "all", "the", "a", "an", "of", "for", "to"
}

class MLPlanner:
    def __init__(self, graph: RelationshipGraph):
        self.graph = graph
        try:
            self.model = MLInference()
        except Exception:
            self.model = None

    def _get_compatible_value(self, table: str, column: str, value: str) -> Tuple[bool, Any]:
        col_info = next((c for t in self.graph.schema.tables if t.name == table for c in t.columns if c.name == column), None)
        if not col_info: return False, None
        
        type_up = col_info.type.upper()
        is_string_col = any(x in type_up for x in ["CHAR", "TEXT", "STRING", "UUID", "JSON"])
        is_numeric_col = any(x in type_up for x in ["INT", "SERIAL", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"])
        is_bool_col = "BOOL" in type_up
        
        val_str = str(value).strip()
        is_alphanumeric = any(c.isalpha() for c in val_str)
        
        if is_alphanumeric and not is_string_col: return False, None
        if is_numeric_col and not is_alphanumeric:
            try: return True, float(val_str) if "." in val_str else int(val_str)
            except: return False, None
        
        if is_bool_col:
            v_low = val_str.lower()
            if v_low in ["true", "1", "yes", "active"]: return True, True
            if v_low in ["false", "0", "no", "inactive"]: return True, False
            return False, None

        return True, val_str

    def _semantic_column_resolver(self, table: str, concept: str, matches: List[MatchResult], question: str) -> Optional[str]:
        resolver = ProjectionResolver()
        schema_elements = [{"type": m.type, "table": m.table, "column": m.column} for m in matches]
        candidates = resolver.resolve(table, concept, schema_elements, embeddings_engine=getattr(self, 'embeddings_engine', None))
        if candidates:
            return candidates[0][0]
        return None

    def create_plan(self, matches: List[MatchResult], question: str) -> QueryPlan:
        q_low = question.lower()
        
        # FIX 1: Primary Entity Detection
        target_table = detect_primary_entity(question, self.graph.schema)
        
        # Fallback if detector misses
        if not target_table:
            matches_sorted = sorted(matches, key=lambda x: x.score, reverse=True)
            table_matches = [m for m in matches_sorted if m.type == 'table']
            if table_matches: target_table = table_matches[0].table

        if not target_table: return self._fallback_plan(matches, question)

        # Tokenize simply
        tokens = [t.strip() for t in re.split(r'\\s+', q_low) if t.strip()]

        # FIX 3: Projection vs Filter Classifier
        projection_tokens = []
        filter_tokens = []
        for token in tokens:
            if token in PROJECTION_WORDS:
                projection_tokens.append(token)
                continue
            if token not in STOP_FILTER_VALUES:
                filter_tokens.append(token)

        # Check for FIX 7: Special Rule for "show <table>"
        if q_low.startswith("show ") and target_table and not projection_tokens and not filter_tokens:
            plan = QueryPlan(
                action="SELECT",
                select_columns=[{"table": target_table, "column": "*", "agg": None, "projected": False}],
                tables=[target_table],
                joins=[],
                filters=[],
                limit=100,
                confidence_score=95.0
            )
            # Annotate intent
            plan.ml_metadata = {"query_intent": QueryIntent.LIST.value, "version": "2.2.0-surgical"}
            return plan

        # General Intent Resolution (Fix 5)
        query_intent = QueryIntent.LIST
        if "count" in q_low or "how many" in q_low:
            query_intent = QueryIntent.COUNT
        elif projection_tokens:
            query_intent = QueryIntent.PROJECTION
        elif filter_tokens:
            query_intent = QueryIntent.FILTER

        agg = None
        if query_intent == QueryIntent.COUNT: agg = "COUNT"
        elif "total" in q_low or "sum" in q_low: agg = "SUM"
        elif "average" in q_low or "avg" in q_low: agg = "AVG"

        intent = {
            "target_table": target_table,
            "projection": [],
            "filters": [],
            "required_tables": {target_table},
            "limit": None,
            "sort": None
        }

        # Resolve Projections
        if projection_tokens:
            for pt in projection_tokens:
                resolved_col = self._semantic_column_resolver(target_table, pt, matches, question)
                if resolved_col:
                    intent["projection"].append({"table": target_table, "column": resolved_col, "agg": agg, "projected": True})
        
        if not intent["projection"]:
            intent["projection"].append({"table": target_table, "column": "*", "agg": agg, "projected": False})

        # Resolve Filters using filtered tokens
        # We'll use the existing string matching logic, but respect STOP_FILTER_VALUES
        col_matches = sorted([m for m in matches if m.type == 'column'], key=lambda x: x.score, reverse=True)
        found_filters_by_range = {}
        
        # Filter matching based on value proximity
        for token in filter_tokens:
            # FIX 4: Ignore Junk Filter Values (Already omitted from filter_tokens)
            if token in SemanticMatcher.STOP_WORDS: continue
            
            # Simple match against known schema elements to see if the token is a value
            # This is a simplification of the complex range logic that was buggy.
            best_m = None
            min_dist = 100
            best_typed_val = None
            
            token_idx = q_low.find(token)
            if token_idx == -1: continue

            # Prioritize target_table
            for m in col_matches:
                if m.table != target_table: continue
                is_comp, t_val = self._get_compatible_value(m.table, m.column, token)
                if not is_comp: continue
                
                # Check if this token matches a categorical profiled value closely (if we had it)
                # or if the column name is nearby
                col_idx = q_low.find(m.token.lower())
                dist = abs(col_idx - token_idx) if col_idx != -1 else 50
                if dist < min_dist:
                    min_dist, best_m, best_typed_val = dist, m, t_val

            if best_m and min_dist < 60:
                cond = FilterCondition(table=best_m.table, column=best_m.column, operator="=", value=best_typed_val)
                if not any(f.column == cond.column and f.value == cond.value for f in intent["filters"]):
                    intent["filters"].append(cond)
                    intent["required_tables"].add(best_m.table)

        # Categorical specific filters (fallback)
        for m in col_matches:
            if m.table != target_table and m.score < 95: continue
            token_l = m.token.lower()
            val = None
            if "girl" in token_l or "female" in token_l: val = "Female"
            elif "boy" in token_l or "male" in token_l: val = "Male"
            elif "paid" in token_l: val = "Paid"
            elif "pending" in token_l: val = "Pending"
            elif "active" in token_l: val = "Active"
            elif "inactive" in token_l: val = "Inactive"
            if val:
                is_comp, t_val = self._get_compatible_value(m.table, m.column, val)
                if is_comp:
                    if not any(f.table == m.table and f.column == m.column for f in intent["filters"]):
                        intent["filters"].append(FilterCondition(table=m.table, column=m.column, operator="=", value=t_val))
                        intent["required_tables"].add(m.table)

        # FIX 2: Stop Automatic Join Explosion
        is_single_entity_query = len(intent["required_tables"]) == 1 and intent["required_tables"].pop() == target_table
        intent["required_tables"].add(target_table)
        
        if is_single_entity_query:
            # NO JOINS
            joins = []
        else:
            joins = self.graph.get_joins_for_tables(intent["required_tables"], semantic_hints=list(intent["required_tables"]))
        
        # Sort & Limit
        if "highest" in q_low or "top" in q_low or "max" in q_low:
            num_cols = sorted([m for m in col_matches if m.table == target_table], key=lambda x: x.score, reverse=True)
            if num_cols: intent["sort"] = {"table": num_cols[0].table, "column": num_cols[0].column, "direction": "DESC"}
        elif "lowest" in q_low or "bottom" in q_low or "min" in q_low:
            num_cols = sorted([m for m in col_matches if m.table == target_table], key=lambda x: x.score, reverse=True)
            if num_cols: intent["sort"] = {"table": num_cols[0].table, "column": num_cols[0].column, "direction": "ASC"}

        limit_match = re.search(r'limit\s+(\d+)|top\s+(\d+)', q_low)
        if limit_match: intent["limit"] = int(next(g for g in limit_match.groups() if g is not None))

        # FIX 6: Confidence Must Penalize Joins and issues
        base_confidence = 85.0 if matches else 40.0
        
        unnecessary_joins = not is_single_entity_query and len(joins) > 3
        unknown_filter = len(filter_tokens) > 0 and len(intent["filters"]) == 0
        guessed_column = len(projection_tokens) > 0 and intent["projection"][0]["column"] == "*"
        ambiguous = False # The ambiguity clarifier will handle hard stops, but we can set a flag
        
        if unnecessary_joins:
            base_confidence -= 30.0
        if unknown_filter:
            base_confidence -= 20.0
        if guessed_column:
            base_confidence -= 20.0
        if ambiguous:
            base_confidence -= 40.0

        join_conf = 1.0 if not joins else self.graph.calculate_join_confidence(intent["required_tables"], joins)
        
        plan = QueryPlan(
            action=agg if agg else "SELECT", 
            select_columns=intent["projection"], 
            tables=list(intent["required_tables"]), 
            joins=joins, 
            filters=intent["filters"], 
            sort=intent["sort"], 
            limit=intent["limit"], 
            confidence_score=max(0.0, base_confidence)
        )
        plan.ml_metadata = {
            "query_intent": query_intent.value, 
            "version": "2.2.0-surgical", 
            "join_confidence": join_conf,
            "penalties": {
                "unnecessary_joins": unnecessary_joins,
                "unknown_filter": unknown_filter,
                "guessed_column": guessed_column
            }
        }
        return plan

    def _fallback_plan(self, matches, question):
        from .planner import QueryPlanner
        return QueryPlanner(self.graph).create_plan(matches, question)
"""

with open("nql/ml_planner.py", "w") as f:
    f.write(new_planner_code)

