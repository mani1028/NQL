from nql.query.projection_resolver import ProjectionResolver
from .matcher import SemanticMatcher
from .models import QueryPlan, MatchResult, FilterCondition, QueryIntent
from .graph import RelationshipGraph
from .date_resolver import DateResolver
from nql.query.entity_detector import detect_primary_entity
from typing import List, Set, Optional, Any, Dict, Tuple
from datetime import date, timedelta
import re

PROJECTION_WORDS = {
    "name", "names", "email", "emails", "phone", "phones", 
    "address", "addresses", "id", "ids"
}

STOP_FILTER_VALUES = {
    "and", "or", "with", "without", "show", "all", "the", "a", "an", "of", "for", "to",
    "named", "called", "where", "is", "are", "was", "were", "be", "in", "on",
    "by", "from", "that", "have", "has", "had", "list", "get", "find", "give",
    "me", "please", "than", "then", "equal", "equals", "greater", "less",
    "more", "fewer", "over", "under", "above", "below", "at", "least", "most",
    "between", "sorted", "order", "ordered", "top", "limit", "first",
    # Aggregation / sort intent words — never filter values.
    "average", "avg", "mean", "total", "sum", "revenue", "sales", "amount",
    "highest", "lowest", "largest", "smallest", "newest", "oldest", "latest",
    "earliest", "recent", "maximum", "minimum", "max", "min", "bottom",
    "count", "many", "how", "much",
}

AGG_DESC_WORDS = ("average", "avg", "mean")
AGG_SUM_WORDS = ("total", "sum", "revenue", "sales")
SORT_DESC_WORDS = ("highest", "top", "max", "maximum", "largest", "biggest",
                   "newest", "latest", "recent")
SORT_ASC_WORDS = ("lowest", "bottom", "min", "minimum", "smallest", "oldest",
                  "earliest")

SORT_COLUMN = re.compile(
    r"\b(?:highest|lowest|largest|smallest|newest|oldest|latest|earliest|"
    r"top|bottom|maximum|minimum|max|min|biggest)\s+(\w+)\b"
)
AGG_MEASURE_SYNONYMS = {
    "amount": ("amount", "total", "value"),
    "revenue": ("revenue", "total", "amount"),
}


class MLPlanner:
    def __init__(self, graph: RelationshipGraph):
        self.graph = graph
        self.embeddings_engine = None
        self.data_profile: Dict[str, Any] = {}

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

    def _match_profiled_value(self, token: str) -> Optional[Tuple[str, str, Any]]:
        """Map a free-text token to (table, column, actual_value) using profiled
        sample values. Fully data-driven: no hardcoded domain dictionaries.
        """
        profile = getattr(self, 'data_profile', None) or {}
        token_l = token.lower().strip()
        if len(token_l) < 2:
            return None
        best = None  # (score, table, column, value)
        for table, cols in profile.items():
            for column, values in cols.items():
                for val in values:
                    val_l = str(val).lower()
                    if token_l == val_l:
                        return (table, column, val)
                    # token is a meaningful substring of a categorical value
                    if token_l in val_l.split() or (len(token_l) >= 4 and token_l in val_l):
                        score = len(token_l) / max(len(val_l), 1)
                        if best is None or score > best[0]:
                            best = (score, table, column, val)
        if best and best[0] >= 0.4:
            return (best[1], best[2], best[3])
        return None

    def _mentioned_tables(self, q_low: str) -> Set[str]:
        """Tables explicitly named in the query (whole-word match, plural-aware)."""
        found: Set[str] = set()
        for t in self.graph.schema.tables:
            names = {t.name.lower(), t.name.rstrip("s").lower(), t.name.lower() + "s"}
            for name in names:
                if re.search(r"\b" + re.escape(name) + r"\b", q_low):
                    found.add(t.name)
                    break
        return found

    def _pick_numeric_column(self, table: str, hint: Optional[str] = None) -> Optional[str]:
        """Best numeric column on a table, optionally matching a name hint."""
        if hint:
            resolved = self._column_from_hint(table, hint, [])
            if resolved:
                col_info = next(
                    (c for t in self.graph.schema.tables if t.name == table
                     for c in t.columns if c.name == resolved),
                    None,
                )
                if col_info and any(x in col_info.type.upper()
                                    for x in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"]):
                    return resolved
        for t in self.graph.schema.tables:
            if t.name != table:
                continue
            for c in t.columns:
                if c.primary_key or c.foreign_key:
                    continue
                type_up = c.type.upper()
                if any(x in type_up for x in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"]):
                    if hint and hint.rstrip("s") in c.name.lower():
                        return c.name
                    return c.name
        return None

    def _pick_date_column(self, table: str) -> Optional[str]:
        for t in self.graph.schema.tables:
            if t.name != table:
                continue
            for c in t.columns:
                name_l = c.name.lower()
                type_up = c.type.upper()
                if "date" in name_l or "year" in name_l:
                    return c.name
                if any(x in type_up for x in ["DATE", "TIME"]):
                    return c.name
        return None

    def _column_from_hint(self, table: str, hint: str,
                          matches: List[MatchResult]) -> Optional[str]:
        hint_l = hint.lower().rstrip("s")
        for t in self.graph.schema.tables:
            if t.name != table:
                continue
            for c in t.columns:
                col_l = c.name.lower()
                if hint_l == col_l or hint_l in col_l or col_l in hint_l:
                    return c.name
        for m in matches:
            if m.type == "column" and m.table == table and hint_l in (m.column or "").lower():
                return m.column
        return None

    def _detect_aggregate(self, q_low: str, target_table: str,
                          matches: List[MatchResult]) -> Tuple[Optional[str], Optional[str]]:
        """Return (AGG_FUNC, column_hint) from natural language."""
        if re.search(r"\bcount\b", q_low) or "how many" in q_low:
            return "COUNT", None
        if re.search(r"\bhow much\b", q_low):
            return "SUM", "amount"
        m = re.search(
            r'\b(?:average|avg|mean)\s+(?:(?:\w+\s+){0,2})?(\w+)\b', q_low
        )
        if m and m.group(1) not in STOP_FILTER_VALUES:
            return "AVG", m.group(1)
        if any(w in q_low for w in AGG_DESC_WORDS):
            return "AVG", None
        m = re.search(r"\b(?:total|sum)\s+(?:\w+\s+)*(\w+)\s*$", q_low)
        if m and m.group(1) not in STOP_FILTER_VALUES:
            return "SUM", m.group(1)
        m = re.search(r"\b(?:total|sum)\s+(\w+)", q_low)
        if m and m.group(1) not in STOP_FILTER_VALUES:
            hint = m.group(1)
            # "total invoice amount" — skip table-name middle tokens.
            if any(hint == t.name.rstrip("s") for t in self.graph.schema.tables):
                tail = re.search(r"\b(?:total|sum)\s+\w+\s+(\w+)\s*$", q_low)
                if tail:
                    return "SUM", tail.group(1)
            return "SUM", hint
        if any(w in q_low for w in AGG_SUM_WORDS):
            return "SUM", None
        return None, None

    def _resolve_sort(self, q_low: str, target_table: str,
                      matches: List[MatchResult], intent: Dict) -> None:
        order = re.search(
            r"\b(?:order(?:ed)?|sort(?:ed)?)\s+by\s+(.+?)"
            r"(?:\s+(ascending|descending|asc|desc))?(?=\s+limit\b|[.!?]*$)",
            q_low,
        )
        if order:
            name, order_word = order.groups()
            table = next(t for t in self.graph.schema.tables if t.name == target_table)
            column = next((c.name for c in table.columns
                           if name == c.name.lower() or name in c.aliases), None)
            if column:
                direction = "DESC" if order_word in ("descending", "desc") else "ASC"
                intent["sort"] = {"table": target_table, "column": column, "direction": direction}
            else:
                intent["planning_error"] = "Please specify a valid column to order by."
            return

        direction = None
        if any(w in q_low for w in SORT_DESC_WORDS):
            direction = "DESC"
        elif any(w in q_low for w in SORT_ASC_WORDS):
            direction = "ASC"
        if not direction:
            return

        col = None
        m = SORT_COLUMN.search(q_low)
        if m and m.group(1) not in STOP_FILTER_VALUES:
            col = self._column_from_hint(target_table, m.group(1), matches)

        if not col and any(w in q_low for w in ("newest", "latest", "recent", "oldest", "earliest")):
            col = self._pick_date_column(target_table)

        if not col:
            col = self._pick_numeric_column(target_table)

        if col:
            intent["sort"] = {"table": target_table, "column": col, "direction": direction}

    def _pick_aggregate_column(self, table: str, agg: str, hint: Optional[str] = None) -> Optional[str]:
        """When aggregating with no explicit column, pick the best numeric column."""
        date_hints = {"date", "year", "month", "day", "time"}
        value_hints = {"rate", "amount", "price", "balance", "total", "salary", "fee",
                       "mark", "age", "quantity", "freight", "budget", "revenue"}
        hint_l = (hint or "").lower().rstrip("s")
        for synonym in AGG_MEASURE_SYNONYMS.get(hint_l, ()):
            for t in self.graph.schema.tables:
                if t.name == table:
                    for c in t.columns:
                        if c.name.lower() == synonym:
                            return c.name

        if hint_l:
            resolved = self._column_from_hint(table, hint, [])
            if resolved:
                col_info = next(
                    (c for t in self.graph.schema.tables if t.name == table
                     for c in t.columns if c.name == resolved),
                    None,
                )
                if col_info:
                    type_up = col_info.type.upper()
                    is_date = any(x in type_up for x in ["DATE", "TIME"]) or "date" in col_info.name.lower()
                    if hint_l in date_hints or not is_date:
                        return resolved

        candidates = []
        for t in self.graph.schema.tables:
            if t.name != table:
                continue
            for c in t.columns:
                if c.primary_key or c.foreign_key:
                    continue
                type_up = c.type.upper()
                if not any(x in type_up for x in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"]):
                    continue
                name_l = c.name.lower()
                is_date = any(x in type_up for x in ["DATE", "TIME"]) or "date" in name_l
                if hint_l in value_hints and is_date:
                    continue
                if hint_l and hint_l in name_l:
                    return c.name
                score = 0
                if any(h in name_l for h in value_hints):
                    score += 10
                if is_date and hint_l not in date_hints:
                    score -= 5
                candidates.append((score, c.name))
        if candidates:
            candidates.sort(reverse=True)
            return candidates[0][1]
        return None

    def _resolve_without(self, q_low: str, target_table: str, intent: Dict) -> None:
        """Handle 'X without Y' — anti-join via NOT EXISTS."""
        match = re.search(r'\bwithout\s+(\w+)', q_low)
        if not match:
            return
        child_token = match.group(1).lower()
        child_table = None
        for t in self.graph.schema.tables:
            if t.name.lower() == child_token or t.name.rstrip("s").lower() == child_token:
                child_table = t.name
                break
        if not child_table or child_table == target_table:
            intent["planning_error"] = "Please specify a related table for the exclusion."
            return
        for edge in self.graph.adj.get(child_table, ()):
            if edge["to"] != target_table:
                continue
            pairs = [
                {"child_column": child, "parent_column": parent}
                for child, parent in edge["pairs"]
            ]
            exclusion = {"child_table": child_table, "parent_table": target_table, **pairs[0]}
            if len(pairs) > 1:
                exclusion["additional"] = pairs[1:]
            intent.setdefault("not_exists", []).append(exclusion)
            return
        intent["planning_error"] = "No declared foreign key supports this exclusion."

    def _resolve_date_filters(self, question: str, target: str, intent: Dict) -> bool:
        period = DateResolver.resolve(question)
        year = re.search(r"\b(before|after|since)\s+((?:19|20)\d{2})\b", question)
        if not period and not year:
            return False

        table = next(t for t in self.graph.schema.tables if t.name == target)
        date_columns = [
            column for column in table.columns
            if any(kind in column.type.upper() for kind in ("DATE", "TIMESTAMP"))
            or ("date" in column.name.lower() and any(
                kind in column.type.upper() for kind in ("CHAR", "TEXT", "STRING")
            ))
        ]
        if not date_columns and not period:
            return False

        explicit = [
            column for column in date_columns
            if any(re.search(r"\b" + re.escape(alias) + r"\b", question)
                   for alias in [column.name.lower(), *column.aliases])
        ]
        candidates = explicit or date_columns
        if len(candidates) != 1:
            intent["planning_error"] = "Please specify which date column to use for this period."
            return True
        column = candidates[0]

        try:
            if period:
                first, last, phrase = period
                start = date.fromisoformat(first)
                end = date.fromisoformat(last) + timedelta(days=1)
                comparator = re.search(r"\b(before|after|since)\s+" + re.escape(phrase), question)
                operator = comparator[1] if comparator else ""
                intent.setdefault("consumed_values", set()).update(phrase.split())
            else:
                operator, value = year.groups()
                intent.setdefault("consumed_values", set()).add(value)
                start = date(int(value), 1, 1)
                end = date(int(value) + 1, 1, 1)
        except ValueError:
            intent["planning_error"] = "The requested date is invalid."
            return True

        windows = {
            "before": [("<", start)],
            "after": [(">=", end)],
            "since": [(">=", start)],
        }
        is_typed_date = any(kind in column.type.upper() for kind in ("DATE", "TIMESTAMP"))
        for op, bound in windows.get(operator, [(">=", start), ("<", end)]):
            intent["filters"].append(FilterCondition(
                table=target, column=column.name, operator=op,
                value=bound if is_typed_date else bound.isoformat(),
            ))
        return True

    def _resolve_comparison_filters(self, q_low: str, target_table: str,
                                    col_matches: List[MatchResult], intent: Dict) -> None:
        """Detect numeric comparison filters like 'over 50', 'before 2020',
        'greater than 100' and attach them to the nearest numeric/date column."""
        number = r"(-?\d+(?:\.\d+)?)(?![\d.-])"
        patterns = [
            (rf"\b(?:greater than|more than|over|above)\s+{number}", ">"),
            (rf"\b(?:less than|fewer than|under|below)\s+{number}", "<"),
            (rf"\b(?:at least|min(?:imum)?)\s+{number}", ">="),
            (rf"\b(?:at most|max(?:imum)?)\s+{number}", "<="),
            (rf"\b(?:equals?|equal to)\s+{number}", "="),
            (r"\bafter\s+(\d{4})\b", ">"),
            (r"\bbefore\s+(\d{4})\b", "<"),
        ]
        def _is_numeric(col_info) -> bool:
            return col_info and any(x in col_info.type.upper()
                                    for x in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"])

        # Prefer an explicitly-matched numeric column on the target table.
        numeric_cols = []  # (table, column)
        for m in col_matches:
            if m.table != target_table:
                continue
            col_info = next((c for t in self.graph.schema.tables if t.name == m.table
                             for c in t.columns if c.name == m.column), None)
            if _is_numeric(col_info):
                numeric_cols.append((m.table, m.column))

        # Fallback: no column named -> use the target table's numeric columns.
        if not numeric_cols:
            for t in self.graph.schema.tables:
                if t.name != target_table:
                    continue
                for c in t.columns:
                    if not c.primary_key and not c.foreign_key and _is_numeric(c):
                        numeric_cols.append((t.name, c.name))

        # Prefer year/date columns when comparing 4-digit years.
        if re.search(r'\b(?:before|after|since)\s+(?:19|20)\d{2}\b', q_low):
            year_cols = []
            for t in self.graph.schema.tables:
                if t.name != target_table:
                    continue
                for c in t.columns:
                    name_l = c.name.lower()
                    type_up = c.type.upper()
                    if "year" in name_l or "date" in name_l:
                        year_cols.append((t.name, c.name))
                    elif any(x in type_up for x in ["INT", "DATE", "TIME"]) and name_l not in ("id",):
                        year_cols.append((t.name, c.name))
            if year_cols:
                numeric_cols = year_cols

        if not numeric_cols:
            return
        between = re.search(r"\bbetween\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", q_low)
        if between:
            values = [float(raw) if "." in raw else int(raw) for raw in between.groups()]
            if values[0] > values[1]:
                intent["planning_error"] = "The lower bound must come before the upper bound."
                return
            table, column = numeric_cols[0]
            intent["filters"].append(FilterCondition(
                table=table, column=column, operator="BETWEEN", value=values,
            ))
            intent.setdefault("consumed_values", set()).update(between.groups())

        comparisons = [(m.start(), op, m[1]) for pattern, op in patterns for m in re.finditer(pattern, q_low)]
        comparisons.extend(
            (match.start(), match[1], match[2])
            for match in re.finditer(rf"(?<![!<>=])(!=|<>|[<>]=?|=)\s*{number}", q_low)
        )
        table, fallback_col = numeric_cols[0]
        target = next(t for t in self.graph.schema.tables if t.name == target_table)
        available = {c.name for c in target.columns if _is_numeric(c)}
        aliases = sorted(
            ((alias, c.name) for c in target.columns if c.name in available
             for alias in {c.name.lower(), *c.aliases}),
            key=lambda pair: (-len(pair[0]), pair),
        )
        seen = set()
        for position, op, raw in comparisons:
            prefix = q_low[:position].rstrip()
            column = next((name for alias, name in aliases
                           if re.search(r"\b" + re.escape(alias) + r"(?:\s+is)?$", prefix)),
                          fallback_col)
            value = float(raw) if "." in raw else int(raw)
            if (column, op, value) in seen:
                continue
            seen.add((column, op, value))
            intent["filters"].append(FilterCondition(table=table, column=column, operator=op, value=value))
            intent.setdefault("consumed_values", set()).add(raw)

    def _semantic_column_resolver(self, table: str, concept: str, matches: List[MatchResult], question: str) -> Optional[str]:
        # 1. Prefer the matcher's own ranking: among column matches for this table
        #    whose matched phrase contains the projection concept, pick the
        #    highest-scoring / most specific one. This lets "father names" resolve
        #    to father_name while "names" resolves to name — no hardcoding.
        concept_l = concept.lower()
        concept_sing = concept_l.rstrip("s")
        col_cands = [m for m in matches if m.type == "column" and m.table == table]
        contextual = [
            m for m in col_cands
            if concept_l in m.token.lower() or concept_sing in m.token.lower()
        ]
        if contextual:
            contextual.sort(key=lambda m: (m.score, len(m.token)), reverse=True)
            return contextual[0].column

        # 2. Fall back to the dedicated projection resolver (semantic/lexical).
        resolver = ProjectionResolver()
        schema_elements = [{"type": m.type, "table": m.table, "column": m.column} for m in matches]
        candidates = resolver.resolve(table, concept, schema_elements, embeddings_engine=getattr(self, 'embeddings_engine', None))
        if candidates:
            return candidates[0][0]

        # 3. Last resort: a column on this table whose name contains the concept.
        for t in self.graph.schema.tables:
            if t.name != table:
                continue
            for c in t.columns:
                if concept_sing and concept_sing in c.name.lower():
                    return c.name
        return None

    def create_plan(self, matches: List[MatchResult], question: str) -> QueryPlan:
        # Normalize bare relationship questions before checking unsupported negation.
        # Qualifiers after the related table are handled by the regular planner.
        relationship = re.search(
            r"\b(?:with|have|has)\s+(?:(no)\s+)?(\w+)(?:\s+records?)?(?=\s*[.!?]*$)",
            question, re.IGNORECASE,
        )
        aliases = {name for table in self.graph.schema.tables
                   for name in (table.name.lower(), table.name.lower().rstrip("s"))}
        if relationship and relationship[2].lower() in aliases:
            operator = "without" if relationship[1] else "with"
            question = f"{question[:relationship.start()]}{operator} {relationship[2]}"
        q_low = question.lower()

        target_table = detect_primary_entity(question, self.graph.schema)
        if not target_table:
            sort_hint = SORT_COLUMN.search(q_low)
            if sort_hint:
                name = sort_hint[1]
                owners = [
                    table.name for table in self.graph.schema.tables
                    if any(name in {col.name.lower(), *col.aliases} for col in table.columns)
                ]
                if len(owners) == 1:
                    target_table = owners[0]
        if not target_table:
            target_table = detect_primary_entity(question, self.graph.schema, self.embeddings_engine)

        # Fallback if detector misses — prefer table matches, then column owner.
        if not target_table:
            matches_sorted = sorted(matches, key=lambda x: x.score, reverse=True)
            table_matches = [m for m in matches_sorted if m.type == 'table']
            if table_matches:
                target_table = table_matches[0].table
            else:
                col_matches = [m for m in matches_sorted if m.type == 'column']
                if col_matches:
                    target_table = col_matches[0].table

        if not target_table:
            return self._fallback_plan(matches, question)

        # "X without Y" — Y is never the primary entity.
        without_match = re.search(r'\bwithout\s+(\w+)', q_low)
        excluded_table = None
        if without_match:
            wt = without_match.group(1).lower()
            for t in self.graph.schema.tables:
                if t.name.lower() == wt or t.name.rstrip("s").lower() == wt:
                    excluded_table = t.name
                    if target_table == excluded_table:
                        # Re-pick primary among remaining mentioned tables.
                        mentioned = self._mentioned_tables(q_low)
                        mentioned.discard(excluded_table)
                        if mentioned:
                            target_table = sorted(
                                mentioned,
                                key=lambda n: q_low.find(n.rstrip("s").lower())
                            )[0]
                    break

        syntax = re.sub(r'"[^"]*"', '""', q_low)
        unsupported = None
        if re.search(r"\bor\b", syntax):
            unsupported = "OR conditions are not supported yet. Ask for each condition separately."
        elif re.search(r"\b(?:no|not|never)\b", syntax):
            unsupported = "This negative filter could not be applied. Try a supported 'without' question."
        if unsupported:
            return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=unsupported)

        limit_match = re.search(r"\b(?:limit|top)\s+(\d+)\b", q_low)
        if not limit_match:
            limit_match = re.match(r"\s*(?:give me|show(?: me)?|list(?: me)?)\s+(\d+)\b", q_low)
        limit = int(limit_match[1]) if limit_match else None

        # Tokenize simply
        tokens = [t.strip() for t in re.split(r'\s+', q_low) if t.strip()]

        # FIX 3: Projection vs Filter Classifier
        comparison_fields = set(re.findall(
            r"\b(\w+)\s*(?:>=|<=|!=|<>|[<>=]|\s+(?:is\s+)?(?:over|under|above|below|between|at least|at most)\b)",
            syntax,
        ))
        projection_tokens = []
        filter_tokens = []
        # Stop-word filter protection
        target_singular = target_table.rstrip('s').lower() if target_table else ""
        target_lower = target_table.lower() if target_table else ""

        # Any token that names a table is an entity reference, never a filter value.
        table_words = set()
        for t in self.graph.schema.tables:
            table_words.add(t.name.lower())
            table_words.add(t.name.rstrip('s').lower())
        
        for token in tokens:
            if token in PROJECTION_WORDS and token not in comparison_fields:
                projection_tokens.append(token)
                continue
            if token in table_words:
                continue
            if token not in STOP_FILTER_VALUES and token != target_lower and token != target_singular:
                filter_tokens.append(token)

        # Check for FIX 7: Special Rule for "show <table>" — but NOT when multiple
        # tables are named ("show directors with schools") or filters are implied.
        mentioned_tables = self._mentioned_tables(q_low)
        if (q_low.startswith("show ") and target_table and not projection_tokens
                and not filter_tokens and len(mentioned_tables) <= 1 and limit is None):
            plan = QueryPlan(
                action="SELECT",
                select_columns=[{"table": target_table, "column": "*", "agg": None, "projected": False}],
                tables=[target_table],
                joins=[],
                filters=[],
                confidence_score=95.0
            )
            # Annotate intent
            plan.ml_metadata = {"query_intent": QueryIntent.LIST.value, "version": "2.2.0-surgical"}
            return plan

        # General Intent Resolution (Fix 5)
        query_intent = QueryIntent.LIST
        if re.search(r"\bcount\b", q_low) or "how many" in q_low:
            query_intent = QueryIntent.COUNT
        elif projection_tokens:
            query_intent = QueryIntent.PROJECTION
        elif filter_tokens:
            query_intent = QueryIntent.FILTER

        agg, agg_hint = self._detect_aggregate(q_low, target_table, matches)
        if agg == "COUNT":
            query_intent = QueryIntent.COUNT
        if agg and re.search(r"\b(?:group(?:ed)?\s+by|per)\s+\w+|(?<!ordered )(?<!sorted )\bby\s+\w+", syntax):
            return QueryPlan(
                tables=[target_table], select_columns=[], joins=[],
                planning_error="Grouped totals are not supported yet. Ask about one group at a time.",
            )

        if agg in ("AVG", "SUM", "MIN", "MAX") and agg_hint:
            equivalent = AGG_MEASURE_SYNONYMS.get(agg_hint, (agg_hint,))
            if not any(self._column_from_hint(target_table, name, matches) for name in equivalent):
                for match in matches:
                    if (
                        match.type == "column" and match.score >= 100 and match.column
                        and agg_hint in match.token.split() and len(match.token.split()) > 1
                    ):
                        target_table = match.table
                        break

        intent = {
            "target_table": target_table,
            "projection": [],
            "filters": [],
            "required_tables": {target_table},
            "limit": limit,
            "sort": None,
            "consumed_values": {limit_match[1]} if limit_match else set(),
        }

        # Resolve Projections
        if projection_tokens:
            for pt in projection_tokens:
                resolved_col = self._semantic_column_resolver(target_table, pt, matches, question)
                if resolved_col:
                    intent["projection"].append({"table": target_table, "column": resolved_col, "agg": agg, "projected": True})
        
        if not intent["projection"]:
            intent["projection"].append({"table": target_table, "column": "*", "agg": agg, "projected": False})

        if agg == "COUNT":
            intent["projection"] = [
                {"table": target_table, "column": "*", "agg": "COUNT", "projected": False}
            ]
        elif agg:
            picked = self._pick_aggregate_column(target_table, agg, agg_hint)
            if picked:
                intent["projection"] = [
                    {"table": target_table, "column": picked, "agg": agg, "projected": True}
                ]

        # Anti-join: "students without attendance" (before multi-table join expansion).
        self._resolve_without(q_low, target_table, intent)
        for ne in intent.get("not_exists", []):
            intent["required_tables"].discard(ne.get("child_table"))

        # Multi-table queries: "directors with schools" → join all named tables.
        if len(mentioned_tables) > 1 and not intent.get("not_exists"):
            intent["required_tables"].update(mentioned_tables)

        # Resolve Filters using filtered tokens.
        col_matches = sorted([m for m in matches if m.type == 'column'], key=lambda x: x.score, reverse=True)

        # 1. Numeric / comparison operators (generic, schema-driven).
        dates_resolved = self._resolve_date_filters(q_low, target_table, intent)
        if not dates_resolved or re.search(r"\b(?:over|under|above|below)\b", q_low):
            self._resolve_comparison_filters(q_low, target_table, col_matches, intent)

        # 2. Value-driven filters: map a filter token to the column whose PROFILED
        #    sample values actually contain that token. This replaces all
        #    hardcoded domain synonyms (gender/status/etc.) with real DB data.
        consumed_tokens: Set[str] = intent.get("consumed_values", set())
        for token in filter_tokens:
            if token in consumed_tokens or token in SemanticMatcher.STOP_WORDS:
                continue
            hit = self._match_profiled_value(token)
            if hit:
                table, column, actual_value = hit
                if not any(f.table == table and f.column == column and f.value == actual_value
                           for f in intent["filters"]):
                    intent["filters"].append(
                        FilterCondition(table=table, column=column, operator="=", value=actual_value)
                    )
                    intent["required_tables"].add(table)
                    consumed_tokens.add(token)

        # 3. Explicit "<column> <value>" equality. Only fires when the column is
        #    literally named in the query and the value sits right next to it.
        #    This is deliberately conservative: unmatched nouns are left alone
        #    (we prefer lower confidence over guessing a bogus filter).
        def _word_idx(haystack: str, needle: str) -> int:
            match = re.search(r'\b' + re.escape(needle) + r'\b', haystack)
            return match.start() if match else -1

        projected_cols = {p["column"] for p in intent["projection"] if p.get("column") != "*"}
        for token in filter_tokens:
            if token in consumed_tokens or token in SemanticMatcher.STOP_WORDS:
                continue
            token_idx = _word_idx(q_low, token)
            if token_idx == -1:
                continue
            best_m, min_dist, best_typed_val = None, 100, None
            for m in col_matches:
                if m.table != target_table or m.column in projected_cols:
                    continue
                col_token = m.token.lower()
                if col_token == token:  # the token *is* the column word
                    continue
                col_idx = _word_idx(q_low, col_token)
                if col_idx == -1:  # column must be explicitly mentioned (whole word)
                    continue
                is_comp, t_val = self._get_compatible_value(m.table, m.column, token)
                if not is_comp:
                    continue
                dist = abs(col_idx - token_idx)
                if dist < min_dist:
                    min_dist, best_m, best_typed_val = dist, m, t_val
            # Require adjacency (column and value next to each other).
            if best_m and min_dist <= len(best_m.token) + 3:
                cond = FilterCondition(table=best_m.table, column=best_m.column, operator="=", value=best_typed_val)
                if not any(f.column == cond.column and f.value == cond.value for f in intent["filters"]):
                    intent["filters"].append(cond)
                    intent["required_tables"].add(best_m.table)

        # FIX 2: Stop Automatic Join Explosion
        is_single_entity_query = len(intent["required_tables"]) == 1 and intent["required_tables"].pop() == target_table
        intent["required_tables"].add(target_table)
        
        if intent.get("not_exists"):
            joins = []
        elif is_single_entity_query:
            joins = []
        else:
            joins = self.graph.get_joins_for_tables(intent["required_tables"], semantic_hints=list(intent["required_tables"]))
        
        # Sort & Limit
        if not agg:
            self._resolve_sort(q_low, target_table, matches, intent)

        if not intent["filters"] and not joins and not intent.get("not_exists"):
            unresolved = re.search(r"\bin\s+([\w-]+)\s*[.!?]*$", q_low)
            if unresolved and unresolved[1] not in table_words:
                intent.setdefault("planning_error", "Please specify the column for the value after 'in'.")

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
        
        count_keys = []
        if agg == "COUNT" and joins:
            primary = next(t for t in self.graph.schema.tables if t.name == target_table)
            count_keys = [column.name for column in primary.columns if column.primary_key]

        plan = QueryPlan(
            action=agg if agg else "SELECT",
            count_keys=count_keys,
            select_columns=intent["projection"], 
            tables=[target_table, *sorted(intent["required_tables"] - {target_table})],
            joins=joins, 
            filters=intent["filters"], 
            sort=intent["sort"], 
            limit=intent["limit"], 
            confidence_score=max(0.0, base_confidence),
            not_exists=intent.get("not_exists", []),
            planning_error=intent.get("planning_error"),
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
