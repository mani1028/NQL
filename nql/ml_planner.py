from nql.query.projection_resolver import ProjectionResolver
from .matcher import SemanticMatcher
from .models import QueryPlan, MatchResult, FilterCondition
from .graph import RelationshipGraph
from .date_resolver import DateResolver
from .ml.inference import MLInference
from typing import List, Set, Optional, Any, Dict, Tuple
import re

class MLPlanner:
    def __init__(self, graph: RelationshipGraph):
        self.graph = graph
        try:
            self.model = MLInference()
        except Exception:
            self.model = None

    def _get_compatible_value(self, table: str, column: str, value: str) -> Tuple[bool, Any]:
        """Centralized type-safety check. Ensures value matches column type."""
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
        # Convert matches back to schema elements format for the resolver
        schema_elements = [{"type": m.type, "table": m.table, "column": m.column} for m in matches]
        candidates = resolver.resolve(table, concept, schema_elements, embeddings_engine=getattr(self, 'embeddings_engine', None))
        if candidates:
            return candidates[0][0] # Return the top candidate column name
        return None

    def create_plan(self, matches: List[MatchResult], question: str) -> QueryPlan:
        if not self.model: return self._fallback_plan(matches, question)
        prediction = self.model.predict(question)
        ml_plan = prediction['plan']
        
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
            else: target_table = matches_sorted[0].table if matches else None

        if not target_table: return self._fallback_plan(matches, question)

        # 2. Intent Detection
        is_show_all = any(x in q_low for x in ["show all", "list all", "display all", "view all", "all schools", "all students"])
        agg = None
        if "how many" in q_low or "count" in q_low: agg = "COUNT"
        elif "total" in q_low or "sum" in q_low: agg = "SUM"
        elif "average" in q_low or "avg" in q_low: agg = "AVG"
        elif "max" in q_low or "highest" in q_low: agg = "MAX"
        elif "min" in q_low or "lowest" in q_low: agg = "MIN"

        intent = {
            "target_table": target_table,
            "projection": [],
            "filters": [],
            "required_tables": {target_table},
            "limit": None,
            "sort": None
        }

        literal_matches = re.finditer(r'\b[A-Za-z]+\d+\b|\b\d+[A-Za-z]+\b|\b\d{4,}\b', question)
        literals = [(l.group(), l.start()) for l in literal_matches]

        # 3. Resolve Projection
        if is_show_all:
            intent["projection"].append({"table": target_table, "column": "*", "agg": agg})
        else:
            projection_trigger_words = {"name": ["names", "name", "full name"], "id": ["ids", "id", "identity", "identifier", "code"], "email": ["emails", "email", "mail"], "phone": ["phones", "phone", "mobile", "contact"], "address": ["address", "location"]}
            
            # RC2-V3: Filter-Aware Projection
            active_concepts = []
            for c, aliases in projection_trigger_words.items():
                for a in aliases:
                    if re.search(rf"\b{a}\b", q_low):
                        is_part_of_filter = False
                        for val_str, _ in literals:
                            if re.search(rf"\b{a}\b\s*[:=]?\s*{val_str}", q_low):
                                is_part_of_filter = True; break
                        if not is_part_of_filter:
                            active_concepts.append(c); break
            
            if active_concepts:
                for concept in active_concepts:
                    resolved_col = self._semantic_column_resolver(target_table, concept, matches, question)
                    if resolved_col: 
                        intent["projection"].append({"table": target_table, "column": resolved_col, "agg": agg, "projected": True})
            
            if not intent["projection"] and ("only" in q_low or "specific" in q_low):
                col_matches_for_target = [m for m in matches if m.type == 'column' and m.table == target_table]
                for m in col_matches_for_target:
                    if m.score > 75:
                        intent["projection"].append({"table": m.table, "column": m.column, "agg": agg, "projected": True})

        if not intent["projection"]:
            intent["projection"].append({"table": target_table, "column": "*", "agg": agg})

        # 4. Resolve Dates
        date_res = DateResolver.resolve(question)
        if date_res:
            start_date, end_date, _ = date_res
            date_col = next((m for m in matches if m.table == target_table and m.column and any(x in m.column.lower() for x in ['date', 'time', 'created', 'joined', 'payment', 'day', 'at', 'dob'])), None)
            if not date_col:
                date_col = next((m for m in matches if m.column and any(x in m.column.lower() for x in ['date', 'time', 'created', 'joined', 'payment', 'day', 'at', 'dob'])), None)
            
            if date_col:
                op, val = ("=", start_date) if start_date == end_date else ("BETWEEN", [start_date, end_date])
                intent["filters"].append(FilterCondition(table=date_col.table, column=date_col.column, operator=op, value=val))
                intent["required_tables"].add(date_col.table)

        # 5. Resolve Filters
        schema_tokens = {m.token.lower() for m in matches if m.score > 85}
        col_matches = sorted([m for m in matches if m.type == 'column'], key=lambda x: x.score, reverse=True)

        should_check_filters = ml_plan.get('has_filter', False) or len(literals) > 0 or any(word in q_low for word in ["boy", "girl", "male", "female", "paid", "pending", "active"])
        
        if should_check_filters:
            found_filters_by_range: Dict[Tuple[int, int], Tuple[FilterCondition, float]] = {}
            ops = {">": r'(?:above|greater than|more than|>)\s*([A-Za-z0-9]+)', "<": r'(?:below|less than|under|<)\s*([A-Za-z0-9]+)', "=": r'(?:equal to|is|in|=)\s*([A-Za-z0-9]+)', "!=": r'(?:not equal to|not)\s*([A-Za-z0-9]+)'}

            for m in col_matches:
                if m.table != target_table and m.score < 95: continue
                token_idx = q_low.find(m.token.lower())
                if token_idx == -1: continue
                
                for op, pattern in ops.items():
                    for val_match in re.finditer(pattern, q_low):
                        if abs(token_idx - val_match.start()) < 40:
                            val_str = val_match.group(1)
                            val_low = val_str.lower()
                            if val_low in SemanticMatcher.STOP_WORDS or val_low in schema_tokens: continue

                            is_compatible, typed_val = self._get_compatible_value(m.table, m.column, val_str)
                            if not is_compatible: continue

                            rng = (val_match.start(1), val_match.end(1))
                            current_best_data = found_filters_by_range.get(rng)
                            if not current_best_data or m.score > current_best_data[1]:
                                found_filters_by_range[rng] = (FilterCondition(table=m.table, column=m.column, operator=op, value=typed_val), m.score)

            # Categorical logic
            for m in col_matches:
                if m.table != target_table and m.score < 95: continue
                token_l = m.token.lower()
                val = None
                if "girl" in token_l or "female" in token_l: val = "Female"
                elif "boy" in token_l or "male" in token_l: val = "Male"
                elif "paid" in token_l: val = "Paid"
                elif "pending" in token_l: val = "Pending"
                if val:
                    is_comp, t_val = self._get_compatible_value(m.table, m.column, val)
                    if is_comp:
                        if not any(f.table == m.table and f.column == m.column for f, s in found_filters_by_range.values()):
                            intent["filters"].append(FilterCondition(table=m.table, column=m.column, operator="=", value=t_val))
                            intent["required_tables"].add(m.table)

            # Proximity Association
            for val_str, val_start in literals:
                val_low = val_str.lower()
                if val_low in SemanticMatcher.STOP_WORDS or val_low in schema_tokens: continue
                    
                if not any(val_start >= r[0] and val_start < r[1] for r in found_filters_by_range.keys()):
                    best_m, min_dist, best_typed_val = None, 100, None
                    # Target Table First
                    for m in col_matches:
                        if m.table != target_table: continue
                        is_comp, t_val = self._get_compatible_value(m.table, m.column, val_str)
                        if not is_comp: continue
                        dist = abs(q_low.find(m.token.lower()) - val_start) * (0.5 if any(x in m.column.lower() for x in ['id', 'code', 'sid']) else 1.0)
                        if dist < min_dist:
                            min_dist, best_m, best_typed_val = dist, m, t_val
                    
                    if not best_m:
                        for m in col_matches:
                            if m.table == target_table: continue
                            is_comp, t_val = self._get_compatible_value(m.table, m.column, val_str)
                            if not is_comp or m.score < 95: continue
                            dist = abs(q_low.find(m.token.lower()) - val_start)
                            if dist < min_dist:
                                min_dist, best_m, best_typed_val = dist, m, t_val
                    
                    if best_m and min_dist < 50:
                        intent["filters"].append(FilterCondition(table=best_m.table, column=best_m.column, operator="=", value=best_typed_val))
                        intent["required_tables"].add(best_m.table)

            for cond, score in found_filters_by_range.values():
                intent["filters"].append(cond); intent["required_tables"].add(cond.table)



        # 7. Final Table Decision
        if len(intent["required_tables"]) > 1:
            all_needed = {p['table'] for p in intent["projection"] if p['column'] != '*'} | {f.table for f in intent["filters"]}
            if len(all_needed) == 1: intent["required_tables"] = all_needed

        # 8. Sort & Limit
        if "highest" in q_low or "top" in q_low or "max" in q_low:
            num_cols = sorted([m for m in col_matches if m.table == target_table], key=lambda x: x.score, reverse=True)
            if num_cols: intent["sort"] = {"table": num_cols[0].table, "column": num_cols[0].column, "direction": "DESC"}
        elif "lowest" in q_low or "bottom" in q_low or "min" in q_low:
            num_cols = sorted([m for m in col_matches if m.table == target_table], key=lambda x: x.score, reverse=True)
            if num_cols: intent["sort"] = {"table": num_cols[0].table, "column": num_cols[0].column, "direction": "ASC"}

        limit_match = re.search(r'limit\s+(\d+)|top\s+(\d+)', q_low)
        if limit_match: intent["limit"] = int(next(g for g in limit_match.groups() if g is not None))
        elif ml_plan.get('has_limit', False): intent["limit"] = 10 

        joins = self.graph.get_joins_for_tables(intent["required_tables"], semantic_hints=list(intent["required_tables"]))
        join_conf = self.graph.calculate_join_confidence(intent["required_tables"], joins)
        plan = QueryPlan(action=agg if agg else "SELECT", select_columns=intent["projection"], tables=list(intent["required_tables"]), joins=joins, filters=intent["filters"], sort=intent["sort"], limit=intent["limit"], confidence_score=0.0)
        plan.ml_metadata = {"prediction": prediction, "version": "2.2.0-surgical", "join_confidence": join_conf, "planner_confidence": prediction.get('confidence', 0.5), "match_decisions": [{"token": m.token, "mapped_to": m.table if m.type == 'table' else f"{m.table}.{m.column}", "type": m.type, "score": m.score} for m in matches if m.score > 85]}
        return plan

    def _fallback_plan(self, matches, question):
        from .planner import QueryPlanner
        return QueryPlanner(self.graph).create_plan(matches, question)
