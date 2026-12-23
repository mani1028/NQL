from nql.query.projection_resolver import ProjectionResolver
from .matcher import SemanticMatcher
from .models import (
    QueryPlan,
    MatchResult,
    FilterCondition,
    FilterGroup,
    HavingCondition,
    QueryIntent,
)
from .graph import RelationshipGraph
from .date_resolver import DateResolver
from .text_utils import singularize, word_forms
from nql.query.entity_detector import detect_primary_entity
from typing import List, Set, Optional, Any, Dict, Tuple
from datetime import date, timedelta
import re

PROJECTION_WORDS = {
    "name", "names", "email", "emails", "phone", "phones",
    "address", "addresses", "id", "ids",
}

STOP_FILTER_VALUES = {
    "and", "or", "not", "no", "never", "except", "with", "without", "show",
    "all", "the", "a", "an", "of", "for", "to", "each", "per", "group",
    "grouped", "having", "named", "called", "where", "is", "are", "was",
    "were", "be", "in", "on", "by", "from", "that", "have", "has", "had",
    "list", "get", "find", "give", "me", "please", "than", "then", "equal",
    "equals", "greater", "less", "more", "fewer", "over", "under", "above",
    "below", "at", "least", "most", "between", "sorted", "order", "ordered",
    "top", "limit", "first", "number",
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

_NUMERIC_TYPES = ("INT", "SERIAL", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE")
_VALUE_HINTS = {
    "rate", "amount", "price", "balance", "total", "salary", "fee",
    "mark", "age", "quantity", "freight", "budget", "revenue", "score", "cost",
}
_COMP_WORD_TO_OP = {
    "greater than": ">",
    "more than": ">",
    "over": ">",
    "above": ">",
    "less than": "<",
    "fewer than": "<",
    "under": "<",
    "below": "<",
    "at least": ">=",
    "minimum": ">=",
    "min": ">=",
    "at most": "<=",
    "maximum": "<=",
    "max": "<=",
    "equals": "=",
    "equal": "=",
    "equal to": "=",
    ">": ">",
    "<": "<",
    ">=": ">=",
    "<=": "<=",
    "=": "=",
    "!=": "!=",
    "<>": "<>",
}
_INVERT_OP = {
    ">": "<=",
    "<": ">=",
    ">=": "<",
    "<=": ">",
    "=": "!=",
    "!=": "=",
    "<>": "=",
}
_COMP_PHRASE_RE = (
    r"(greater than|more than|over|above|less than|fewer than|under|below|"
    r"at least|at most|equal to|equals|equal|>=|<=|!=|<>|[<>=])"
)


def _is_numeric_col(col) -> bool:
    type_up = col.type.upper()
    return any(x in type_up for x in _NUMERIC_TYPES)


def _parse_num(raw: str):
    return float(raw) if "." in raw else int(raw)


class RulePlanner:
    """Deterministic, schema-grounded natural-language to QueryPlan compiler."""

    def __init__(self, graph: RelationshipGraph):
        self.graph = graph
        self.embeddings_engine = None
        self.data_profile: Dict[str, Any] = {}

    def _get_table(self, name: str):
        return next((t for t in self.graph.schema.tables if t.name == name), None)

    def _find_table_by_word(self, word: str) -> Optional[str]:
        w = word.lower().strip()
        if not w:
            return None
        w_sing = singularize(w)
        for t in self.graph.schema.tables:
            forms = word_forms(t.name)
            if w in forms or w_sing in forms:
                return t.name
            for alias in t.aliases:
                if w in word_forms(alias):
                    return t.name
        return None

    def _find_column_exact_or_alias(self, table: str, name: str) -> Optional[str]:
        t = self._get_table(table)
        if not t:
            return None
        n = name.lower().strip()
        n_sing = singularize(n)
        for c in t.columns:
            c_forms = word_forms(c.name)
            if n == c.name.lower() or n in c_forms or n_sing == singularize(c.name):
                return c.name
            for alias in c.aliases:
                if n == alias.lower() or n_sing == singularize(alias):
                    return c.name
        return None

    def _pick_display_column(self, table: str) -> str:
        t = self._get_table(table)
        if not t or not t.columns:
            return "id"
        preferred = ("name", "title", "label", "code")
        for pref in preferred:
            for c in t.columns:
                if c.name.lower() == pref:
                    return c.name
        for pref in preferred:
            for c in t.columns:
                if pref in c.name.lower() and not c.primary_key and not c.foreign_key:
                    return c.name
        for c in t.columns:
            if not c.primary_key and not c.foreign_key:
                if any(x in c.type.upper() for x in ("CHAR", "TEXT", "STRING")):
                    return c.name
        for c in t.columns:
            if c.primary_key:
                return c.name
        return t.columns[0].name

    def _get_compatible_value(self, table: str, column: str, value: str) -> Tuple[bool, Any]:
        col_info = next(
            (c for t in self.graph.schema.tables if t.name == table for c in t.columns if c.name == column),
            None,
        )
        if not col_info:
            return False, None

        type_up = col_info.type.upper()
        is_string_col = any(x in type_up for x in ["CHAR", "TEXT", "STRING", "UUID", "JSON"])
        is_numeric_col = any(x in type_up for x in _NUMERIC_TYPES)
        is_bool_col = "BOOL" in type_up

        val_str = str(value).strip().strip("'\"")
        if not val_str:
            return False, None
        is_alphanumeric = any(c.isalpha() for c in val_str)

        if is_alphanumeric and not is_string_col and not is_bool_col:
            return False, None
        if is_numeric_col and not is_alphanumeric:
            try:
                return True, float(val_str) if "." in val_str else int(val_str)
            except ValueError:
                return False, None

        if is_bool_col:
            v_low = val_str.lower()
            if v_low in ["true", "1", "yes", "active"]:
                return True, True
            if v_low in ["false", "0", "no", "inactive"]:
                return True, False
            return False, None

        return True, val_str

    def _match_profiled_value(self, token: str, preferred_table: Optional[str] = None,
                              preferred_column: Optional[str] = None) -> Optional[Tuple[str, str, Any]]:
        """Map a free-text token to (table, column, actual_value) using profiled sample values."""
        profile = getattr(self, "data_profile", None) or {}
        token_l = token.lower().strip().strip("'\"")
        if len(token_l) < 1:
            return None
        if len(token_l) < 2 and not preferred_column:
            return None

        best = None
        for table, cols in profile.items():
            if preferred_table and table != preferred_table:
                continue
            for column, values in cols.items():
                if preferred_column and column != preferred_column:
                    continue
                for val in values:
                    val_l = str(val).lower()
                    if token_l == val_l:
                        return (table, column, val)
                    if len(token_l) >= 2 and (token_l in val_l.split() or (len(token_l) >= 4 and token_l in val_l)):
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
            for name in word_forms(t.name):
                if re.search(r"\b" + re.escape(name) + r"\b", q_low):
                    found.add(t.name)
                    break
        return found

    def _pick_numeric_column(self, table: str, hint: Optional[str] = None) -> Optional[str]:
        """Best numeric column on a table.

        When an explicit hint is supplied, only returns a numeric column that
        actually matches the hint (never silently falls back to an unrelated
        column). When hint is None, prefers non-key measure columns.
        """
        t = self._get_table(table)
        if not t:
            return None

        if hint:
            resolved = self._column_from_hint(table, hint, [])
            if resolved:
                col_info = next((c for c in t.columns if c.name == resolved), None)
                if col_info and _is_numeric_col(col_info):
                    return resolved
            hint_s = singularize(hint)
            for c in t.columns:
                if not c.primary_key and not c.foreign_key and _is_numeric_col(c):
                    if hint_s and hint_s in c.name.lower():
                        return c.name
            return None

        candidates = []
        for idx, c in enumerate(t.columns):
            if c.primary_key or c.foreign_key or not _is_numeric_col(c):
                continue
            name_l = c.name.lower()
            score = 0
            if any(h in name_l for h in _VALUE_HINTS):
                score += 10
            if "year" in name_l or "date" in name_l:
                score -= 2
            candidates.append((score, -idx, c.name))
        if candidates:
            candidates.sort(reverse=True)
            return candidates[0][2]
        return None

    def _pick_date_column(self, table: str) -> Optional[str]:
        t = self._get_table(table)
        if not t:
            return None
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
        hint_s = singularize(hint)
        t = self._get_table(table)
        if t:
            for c in t.columns:
                col_l = c.name.lower()
                col_s = singularize(col_l)
                if hint_s == col_l or hint_s == col_s or (len(hint_s) >= 3 and (hint_s in col_l or col_s in hint_s)):
                    return c.name
                for alias in c.aliases:
                    if hint_s == singularize(alias):
                        return c.name
        for m in matches:
            if m.type == "column" and m.table == table and hint_s in (m.column or "").lower():
                return m.column
        return None

    def _detect_aggregate(self, q_low: str, target_table: str,
                          matches: List[MatchResult], has_group_phrase: bool = False) -> Tuple[Optional[str], Optional[str]]:
        """Return (AGG_FUNC, column_hint) from natural language."""
        hint_stops = STOP_FILTER_VALUES - {"amount", "revenue", "sales", "total"}
        if re.search(r"\bcount\b", q_low) or "how many" in q_low or re.search(r"\bnumber of\b", q_low):
            return "COUNT", None
        if re.search(r"\bhow much\b", q_low):
            return "SUM", "amount"
        m = re.search(r"\b(?:average|avg|mean)\s+(?:of\s+)?(\w+)(?:\s+(\w+))?", q_low)
        if m:
            first, second = m.group(1), m.group(2)
            if first in hint_stops:
                pass
            elif self._find_table_by_word(first) and second and second not in hint_stops:
                return "AVG", second
            else:
                return "AVG", first
        if any(re.search(r"\b" + w + r"\b", q_low) for w in AGG_DESC_WORDS):
            return "AVG", None
        m = re.search(
            r"\b(?:total|sum)\s+(?:of\s+)?(?:(\w+)\s+)?(\w+)\s+(?:per|by|group(?:ed)?\s+by|for\s+each|in\s+each)\b",
            q_low,
        )
        if m and m.group(2) not in hint_stops:
            return "SUM", m.group(2)
        m = re.search(r"\b(?:total|sum)\s+(?:of\s+)?(?:\w+\s+)*(\w+)\s*$", q_low)
        if m and m.group(1) not in hint_stops:
            return "SUM", m.group(1)
        m = re.search(r"\b(?:total|sum)\s+(?:of\s+)?(\w+)", q_low)
        if m and m.group(1) not in hint_stops:
            hint = m.group(1)
            if self._find_table_by_word(hint):
                tail = re.search(r"\b(?:total|sum)\s+(?:of\s+)?\w+\s+(\w+)(?:\s+(?:per|by|group)|\s*$)", q_low)
                if tail and tail.group(1) not in hint_stops:
                    return "SUM", tail.group(1)
            return "SUM", hint
        if any(re.search(r"\b" + w + r"\b", q_low) for w in AGG_SUM_WORDS):
            return "SUM", None
        if has_group_phrase:
            m = re.search(r"\b(?:max|maximum|highest)\s+(?:of\s+)?(\w+)\b", q_low)
            if m and m.group(1) not in hint_stops:
                return "MAX", m.group(1)
            m = re.search(r"\b(?:min|minimum|lowest)\s+(?:of\s+)?(\w+)\b", q_low)
            if m and m.group(1) not in hint_stops:
                return "MIN", m.group(1)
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
            name = name.strip()
            column = self._find_column_exact_or_alias(target_table, name)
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
        hint_l = singularize(hint) if hint else ""
        for synonym in AGG_MEASURE_SYNONYMS.get(hint_l, ()):
            t = self._get_table(table)
            if t:
                for c in t.columns:
                    if c.name.lower() == synonym:
                        return c.name

        if hint_l:
            resolved = self._column_from_hint(table, hint, [])
            if resolved:
                t = self._get_table(table)
                col_info = next((c for c in t.columns if c.name == resolved), None) if t else None
                if col_info:
                    type_up = col_info.type.upper()
                    is_date = any(x in type_up for x in ["DATE", "TIME"]) or "date" in col_info.name.lower()
                    if hint_l in date_hints or not is_date:
                        return resolved

        candidates = []
        t = self._get_table(table)
        if not t:
            return None
        for c in t.columns:
            if c.primary_key or c.foreign_key:
                continue
            type_up = c.type.upper()
            if not _is_numeric_col(c):
                continue
            name_l = c.name.lower()
            is_date = any(x in type_up for x in ["DATE", "TIME"]) or "date" in name_l
            if hint_l in _VALUE_HINTS and is_date:
                continue
            if hint_l and hint_l in name_l:
                return c.name
            score = 0
            if any(h in name_l for h in _VALUE_HINTS):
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
        match = re.search(r"\bwithout\s+(\w+)", q_low)
        if not match:
            return
        child_token = match.group(1).lower()
        child_table = self._find_table_by_word(child_token)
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

        table = self._get_table(target)
        if not table:
            return False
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

        numeric_cols = []
        target = self._get_table(target_table)
        if not target:
            return
        for m in col_matches:
            if m.table != target_table:
                continue
            for c in target.columns:
                if c.name == m.column and _is_numeric_col(c):
                    numeric_cols.append((target.name, c.name))
        if not numeric_cols:
            for c in target.columns:
                if not c.primary_key and not c.foreign_key and _is_numeric_col(c):
                    numeric_cols.append((target.name, c.name))

        if re.search(r"\b(?:before|after|since)\s+(?:19|20)\d{2}\b", q_low):
            year_cols = []
            for c in target.columns:
                name_l = c.name.lower()
                type_up = c.type.upper()
                if "year" in name_l or "date" in name_l:
                    year_cols.append((target.name, c.name))
                elif any(x in type_up for x in ["INT", "DATE", "TIME"]) and name_l not in ("id",):
                    year_cols.append((target.name, c.name))
            if year_cols:
                numeric_cols = year_cols

        if not numeric_cols:
            return

        consumed = intent.setdefault("consumed_values", set())
        between = re.search(r"\bbetween\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", q_low)
        if between:
            values = [_parse_num(raw) for raw in between.groups()]
            if values[0] > values[1]:
                intent["planning_error"] = "The lower bound must come before the upper bound."
                return
            table, column = numeric_cols[0]
            intent["filters"].append(FilterCondition(
                table=table, column=column, operator="BETWEEN", value=values,
            ))
            consumed.update(between.groups())

        comparisons = [(m.start(), op, m[1]) for pattern, op in patterns for m in re.finditer(pattern, q_low)]
        comparisons.extend(
            (match.start(), match[1], match[2])
            for match in re.finditer(rf"(?<![!<>=])(!=|<>|[<>]=?|=)\s*{number}", q_low)
        )
        table, fallback_col = numeric_cols[0]
        available = {c.name for c in target.columns if _is_numeric_col(c)}
        aliases = sorted(
            ((alias, c.name) for c in target.columns if c.name in available
             for alias in {c.name.lower(), *c.aliases}),
            key=lambda pair: (-len(pair[0]), pair),
        )
        seen = set()
        for position, op, raw in comparisons:
            if raw in consumed:
                continue
            prefix = q_low[:position].rstrip()
            column = next(
                (name for alias, name in aliases
                 if re.search(r"\b" + re.escape(alias) + r"(?:\s+is)?$", prefix)),
                fallback_col,
            )
            value = _parse_num(raw)
            if (column, op, value) in seen:
                continue
            seen.add((column, op, value))
            intent["filters"].append(FilterCondition(table=table, column=column, operator=op, value=value))
            consumed.add(raw)

    def _resolve_having_natural(self, q_low: str, target_table: str, intent: Dict) -> bool:
        """Handle natural-English HAVING queries:
        - 'schools with more than 5 students'
        - 'categories with average price over 50'
        """
        consumed = intent.setdefault("consumed_values", set())

        m_cnt = re.search(
            rf"\bwith\s+{_COMP_PHRASE_RE}\s+(\d+)\s+(\w+)\b",
            q_low,
        )
        if m_cnt:
            comp_phrase, raw_num, child_word = m_cnt.group(1), m_cnt.group(2), m_cnt.group(3)
            child_table = self._find_table_by_word(child_word)
            if child_table and child_table != target_table:
                joins = self.graph.get_joins_for_tables({target_table, child_table})
                if joins:
                    op = _COMP_WORD_TO_OP[comp_phrase]
                    display_col = self._pick_display_column(target_table)
                    intent["projection"] = [
                        {"table": target_table, "column": display_col, "agg": None, "projected": True},
                        {"table": child_table, "column": "*", "agg": "COUNT", "projected": False},
                    ]
                    intent["group_by"] = [{"table": target_table, "column": display_col}]
                    intent["having"].append(
                        HavingCondition(agg="COUNT", table=child_table, column="*", operator=op, value=int(raw_num))
                    )
                    intent["required_tables"].add(child_table)
                    consumed.update({raw_num, child_word})
                    intent["agg_override"] = "COUNT"
                    return True

        m_agg = re.search(
            rf"\b(?:with|having)\s+(average|avg|mean|total|sum|min|minimum|max|maximum)\s+(\w+)\s+{_COMP_PHRASE_RE}\s+(-?\d+(?:\.\d+)?)",
            q_low,
        )
        if m_agg:
            agg_word, metric_word, comp_phrase, raw_num = m_agg.groups()
            agg_map = {
                "average": "AVG", "avg": "AVG", "mean": "AVG",
                "total": "SUM", "sum": "SUM",
                "min": "MIN", "minimum": "MIN",
                "max": "MAX", "maximum": "MAX",
            }
            agg_fn = agg_map[agg_word]
            op = _COMP_WORD_TO_OP[comp_phrase]
            num_val = _parse_num(raw_num)

            metric_table = None
            metric_col = None
            own_col = self._pick_numeric_column(target_table, metric_word)
            if own_col:
                metric_table, metric_col = target_table, own_col
            else:
                for edge in self.graph.adj.get(target_table, ()):
                    neighbor = edge["to"]
                    ncol = self._pick_numeric_column(neighbor, metric_word)
                    if ncol:
                        metric_table, metric_col = neighbor, ncol
                        break
                if not metric_col:
                    for t in self.graph.schema.tables:
                        if t.name == target_table:
                            continue
                        ncol = self._pick_numeric_column(t.name, metric_word)
                        if ncol and self.graph.get_joins_for_tables({target_table, t.name}):
                            metric_table, metric_col = t.name, ncol
                            break

            if metric_table and metric_col:
                display_col = self._pick_display_column(target_table)
                intent["projection"] = [
                    {"table": target_table, "column": display_col, "agg": None, "projected": True},
                    {"table": metric_table, "column": metric_col, "agg": agg_fn, "projected": True},
                ]
                intent["group_by"] = [{"table": target_table, "column": display_col}]
                intent["having"].append(
                    HavingCondition(agg=agg_fn, table=metric_table, column=metric_col, operator=op, value=num_val)
                )
                intent["required_tables"].add(metric_table)
                consumed.update({raw_num, metric_word, agg_word})
                intent["agg_override"] = agg_fn
                return True

        return False

    def _resolve_group_by(self, q_low: str, syntax: str, target_table: str,
                          agg: Optional[str], agg_hint: Optional[str],
                          matches: List[MatchResult], intent: Dict) -> Optional[Tuple[str, str]]:
        """Detect and resolve GROUP BY phrases ('per X', 'grouped by X', 'by X').

        Returns (group_table, group_column) if resolved, or sets
        intent['planning_error'] when an explicit grouping phrase cannot be
        grounded to the schema.
        """
        cleaned = re.sub(
            r"\b(?:order(?:ed)?|sort(?:ed)?)\s+by\s+.+$",
            "",
            syntax,
        )
        m = re.search(
            r"\b(?:group(?:ed)?\s+by|per|for\s+each|in\s+each)\s+([a-zA-Z_][\w\s]{0,30}?)"
            r"(?=\s+(?:with|where|having|limit|top)\b|[.!?]*$)",
            cleaned,
        )
        explicit_by = False
        if not m and agg:
            m = re.search(
                r"\bby\s+([a-zA-Z_][\w]{0,30})(?=\s+(?:with|where|having|limit|top)\b|[.!?]*$)",
                cleaned,
            )
            explicit_by = bool(m)

        if not m:
            return None

        raw_phrase = m.group(1).strip()
        raw_phrase = re.sub(r"^(?:the|each|every)\s+", "", raw_phrase).strip()
        if not raw_phrase:
            return None

        col = self._find_column_exact_or_alias(target_table, raw_phrase)
        if not col and " " in raw_phrase:
            col = self._find_column_exact_or_alias(target_table, raw_phrase.replace(" ", "_"))
        if col:
            intent.setdefault("consumed_values", set()).update(raw_phrase.split())
            return (target_table, col)

        rel_table = self._find_table_by_word(raw_phrase)
        if not rel_table and " " in raw_phrase:
            parts = raw_phrase.split()
            maybe_t = self._find_table_by_word(parts[0])
            if maybe_t:
                maybe_c = self._find_column_exact_or_alias(maybe_t, "_".join(parts[1:]))
                if maybe_c and self.graph.get_joins_for_tables({target_table, maybe_t}):
                    intent["required_tables"].add(maybe_t)
                    intent.setdefault("consumed_values", set()).update(parts)
                    return (maybe_t, maybe_c)

        if rel_table:
            if rel_table == target_table:
                display_col = self._pick_display_column(target_table)
                intent.setdefault("consumed_values", set()).update(raw_phrase.split())
                return (target_table, display_col)
            if self.graph.get_joins_for_tables({target_table, rel_table}):
                display_col = self._pick_display_column(rel_table)
                intent["required_tables"].add(rel_table)
                intent.setdefault("consumed_values", set()).update(raw_phrase.split())
                return (rel_table, display_col)

        for edge in self.graph.adj.get(target_table, ()):
            neighbor = edge["to"]
            ncol = self._find_column_exact_or_alias(neighbor, raw_phrase)
            if ncol:
                intent["required_tables"].add(neighbor)
                intent.setdefault("consumed_values", set()).update(raw_phrase.split())
                return (neighbor, ncol)

        if not explicit_by or agg:
            intent["planning_error"] = (
                f"Could not find a column or related table matching '{raw_phrase}' to group by."
            )
        return None

    def _resolve_explicit_having(self, q_low: str, target_table: str,
                                 agg: Optional[str], agg_col: Optional[str], intent: Dict) -> None:
        """Handle explicit 'having ...' clauses on grouped queries."""
        m = re.search(
            rf"\bhaving\s+(?:(count|sum|avg|average|min|minimum|max|maximum)(?:\s*\([^)]*\))?\s*)?"
            rf"(?:of\s+)?(?:(\w+)\s+)?{_COMP_PHRASE_RE}\s*(-?\d+(?:\.\d+)?)",
            q_low,
        )
        if not m:
            return
        agg_word, col_hint, comp_phrase, raw_num = m.groups()
        agg_map = {
            "count": "COUNT", "sum": "SUM", "avg": "AVG", "average": "AVG",
            "min": "MIN", "minimum": "MIN", "max": "MAX", "maximum": "MAX",
        }
        h_agg = agg_map.get(agg_word, agg or "COUNT")
        op = _COMP_WORD_TO_OP[comp_phrase]
        num_val = _parse_num(raw_num)

        if h_agg == "COUNT":
            h_table, h_col = target_table, "*"
        else:
            h_table = target_table
            h_col = None
            if col_hint and col_hint not in STOP_FILTER_VALUES:
                h_col = self._pick_numeric_column(target_table, col_hint)
            if not h_col:
                h_col = agg_col or self._pick_numeric_column(target_table)
            if not h_col:
                intent["planning_error"] = "Please specify a valid numeric column for HAVING."
                return

        intent["having"].append(
            HavingCondition(agg=h_agg, table=h_table, column=h_col, operator=op, value=num_val)
        )
        intent.setdefault("consumed_values", set()).add(raw_num)
        if col_hint:
            intent["consumed_values"].add(col_hint)

    def _resolve_value_token(self, raw_val: str, target_table: str,
                             explicit_col: Optional[str] = None) -> Optional[Tuple[str, str, Any]]:
        """Resolve a single categorical/literal value to (table, column, typed_val)."""
        cleaned = raw_val.strip().strip("'\"")
        if not cleaned:
            return None
        if explicit_col:
            prof = self._match_profiled_value(cleaned, preferred_table=target_table, preferred_column=explicit_col)
            if prof:
                return prof
            ok, typed = self._get_compatible_value(target_table, explicit_col, cleaned)
            if ok:
                return (target_table, explicit_col, typed)
            return None
        prof = self._match_profiled_value(cleaned, preferred_table=target_table)
        if prof:
            return prof
        return self._match_profiled_value(cleaned)

    def _resolve_negation(self, question: str, q_low: str, syntax: str,
                          target_table: str, col_matches: List[MatchResult], intent: Dict) -> bool:
        """Resolve negative filters ('not in', 'status not cancelled', 'not from USA',
        'not over 80', 'except female').

        Returns True if a negation was present and resolved cleanly, or sets
        intent['planning_error'] if a negation word could not be safely grounded.
        """
        if not re.search(r"\b(?:no|not|never|except)\b", syntax):
            return False

        consumed = intent.setdefault("consumed_values", set())
        resolved_any = False
        q_orig = question

        for m in re.finditer(r"\b(\w+)\s+(?:is\s+)?not\s+in\s*\(([^)]+)\)", q_orig, re.IGNORECASE):
            col_word, raw_list = m.group(1), m.group(2)
            col = self._find_column_exact_or_alias(target_table, col_word)
            if not col:
                continue
            vals = []
            for part in raw_list.split(","):
                res = self._resolve_value_token(part, target_table, explicit_col=col)
                if res:
                    vals.append(res[2])
                    consumed.add(part.strip().strip("'\"").lower())
            if vals:
                intent["filters"].append(FilterCondition(table=target_table, column=col, operator="NOT IN", value=vals))
                consumed.add(col_word.lower())
                resolved_any = True

        if not resolved_any:
            m_not_or = re.search(
                r"\b(?:(\w+)\s+(?:is\s+)?not(?:\s+in)?|not\s+(?:in|from)(?:\s+(\w+))?)\s+"
                r"([\w'-]+(?:\s*,\s*[\w'-]+)*\s+or\s+[\w'-]+)\b",
                q_orig,
                re.IGNORECASE,
            )
            if m_not_or:
                col_a, col_b, rhs = m_not_or.groups()
                col = None
                if col_a:
                    col = self._find_column_exact_or_alias(target_table, col_a)
                if not col and col_b:
                    col = self._find_column_exact_or_alias(target_table, col_b)
                raw_items = [x.strip() for x in re.split(r"\s*,\s*or\s+|\s+or\s+|\s*,\s*", rhs) if x.strip()]
                resolved_items = []
                for item in raw_items:
                    res = self._resolve_value_token(item, target_table, explicit_col=col)
                    if res:
                        resolved_items.append(res)
                if len(resolved_items) == len(raw_items) and len(resolved_items) >= 2:
                    t_set = {(r[0], r[1]) for r in resolved_items}
                    if len(t_set) == 1:
                        t_name, c_name = next(iter(t_set))
                        intent["filters"].append(
                            FilterCondition(table=t_name, column=c_name, operator="NOT IN", value=[r[2] for r in resolved_items])
                        )
                        intent["required_tables"].add(t_name)
                        for item in raw_items:
                            consumed.add(item.lower())
                        if col_a:
                            consumed.add(col_a.lower())
                        if col_b:
                            consumed.add(col_b.lower())
                        intent["or_resolved"] = True
                        resolved_any = True

        if not resolved_any:
            m_inv = re.search(
                rf"\b(?:(\w+)\s+(?:is\s+|are\s+)?)?not\s+{_COMP_PHRASE_RE}\s+(-?\d+(?:\.\d+)?)",
                q_low,
            )
            if m_inv:
                col_word, comp_phrase, raw_num = m_inv.groups()
                col = None
                if col_word and col_word not in STOP_FILTER_VALUES:
                    col = self._pick_numeric_column(target_table, col_word)
                if not col:
                    col = self._pick_numeric_column(target_table)
                if col:
                    op = _INVERT_OP[_COMP_WORD_TO_OP[comp_phrase]]
                    intent["filters"].append(
                        FilterCondition(table=target_table, column=col, operator=op, value=_parse_num(raw_num))
                    )
                    consumed.add(raw_num)
                    if col_word:
                        consumed.add(col_word)
                    resolved_any = True

        if not resolved_any:
            m_eq = re.search(
                r"\b(\w+)\s+(?:is\s+)?not\s+(?:equal\s+to\s+|in\s+)?([\w'-]+)\b",
                q_orig,
                re.IGNORECASE,
            )
            if m_eq:
                col_word, val_word = m_eq.groups()
                col = self._find_column_exact_or_alias(target_table, col_word)
                _CLAUSE_STOPS = {"and", "or", "not", "where", "with", "from", "order", "group", "limit", "having"}
                if col and val_word.lower() not in _CLAUSE_STOPS:
                    res = self._resolve_value_token(val_word, target_table, explicit_col=col)
                    if res:
                        intent["filters"].append(
                            FilterCondition(table=res[0], column=res[1], operator="!=", value=res[2])
                        )
                        intent["required_tables"].add(res[0])
                        consumed.update({col_word.lower(), val_word.lower()})
                        resolved_any = True

        if not resolved_any:
            m_prep = re.search(
                r"\bnot\s+(?:in|from)\s+(\w+)(?:\s+([\w'-]+))?",
                q_orig,
                re.IGNORECASE,
            )
            if m_prep:
                w1, w2 = m_prep.groups()
                col = self._find_column_exact_or_alias(target_table, w1)
                _CLAUSE_STOPS = {"and", "or", "not", "where", "with", "from", "order", "group", "limit", "having"}
                if col and w2 and w2.lower() not in _CLAUSE_STOPS:
                    res = self._resolve_value_token(w2, target_table, explicit_col=col)
                    if res:
                        intent["filters"].append(
                            FilterCondition(table=res[0], column=res[1], operator="!=", value=res[2])
                        )
                        intent["required_tables"].add(res[0])
                        consumed.update({w1.lower(), w2.lower()})
                        resolved_any = True
                elif not col and w1.lower() not in STOP_FILTER_VALUES:
                    res = self._resolve_value_token(w1, target_table)
                    if res:
                        intent["filters"].append(
                            FilterCondition(table=res[0], column=res[1], operator="!=", value=res[2])
                        )
                        intent["required_tables"].add(res[0])
                        consumed.add(w1.lower())
                        resolved_any = True

        if not resolved_any:
            m_prof = re.search(r"\b(?:not|except)\s+([\w'-]+)\b", q_orig, re.IGNORECASE)
            if m_prof and m_prof.group(1).lower() not in STOP_FILTER_VALUES:
                val_word = m_prof.group(1)
                res = self._resolve_value_token(val_word, target_table)
                if res:
                    intent["filters"].append(
                        FilterCondition(table=res[0], column=res[1], operator="!=", value=res[2])
                    )
                    intent["required_tables"].add(res[0])
                    consumed.add(val_word.lower())
                    resolved_any = True

        if not resolved_any:
            intent["planning_error"] = (
                "This negative filter could not be applied. Specify the column and value "
                "(e.g. 'orders with status not cancelled') or use a 'without' question."
            )
            return False

        return True

    def _resolve_in_and_or(self, question: str, q_low: str, syntax: str,
                           target_table: str, col_matches: List[MatchResult], intent: Dict) -> None:
        """Resolve explicit IN (...) lists and OR conditions into FilterCondition(IN) or FilterGroup(OR)."""
        consumed = intent.setdefault("consumed_values", set())

        for m in re.finditer(r"(?<!not\s)\b(\w+)\s+in\s*\(([^)]+)\)", question, re.IGNORECASE):
            col_word, raw_list = m.group(1), m.group(2)
            col = self._find_column_exact_or_alias(target_table, col_word)
            if not col:
                continue
            vals = []
            for part in raw_list.split(","):
                res = self._resolve_value_token(part, target_table, explicit_col=col)
                if res:
                    vals.append(res[2])
                    consumed.add(part.strip().strip("'\"").lower())
            if vals:
                intent["filters"].append(FilterCondition(table=target_table, column=col, operator="IN", value=vals))
                consumed.add(col_word.lower())

        if not re.search(r"\bor\b", syntax) or intent.get("or_resolved"):
            return

        comp_or = re.search(
            rf"\b(?:(\w+)\s+(?:is\s+)?)?{_COMP_PHRASE_RE}\s*(-?\d+(?:\.\d+)?)\s+or\s+"
            rf"(?:(\w+)\s+(?:is\s+)?)?{_COMP_PHRASE_RE}\s*(-?\d+(?:\.\d+)?)",
            q_low,
        )
        if comp_or:
            col1_w, op1_w, num1, col2_w, op2_w, num2 = comp_or.groups()
            col1 = self._pick_numeric_column(target_table, col1_w) if col1_w and col1_w not in STOP_FILTER_VALUES else None
            if not col1:
                col1 = self._pick_numeric_column(target_table)
            col2 = self._pick_numeric_column(target_table, col2_w) if col2_w and col2_w not in STOP_FILTER_VALUES else col1
            if col1 and col2:
                cond1 = FilterCondition(table=target_table, column=col1, operator=_COMP_WORD_TO_OP[op1_w], value=_parse_num(num1))
                cond2 = FilterCondition(table=target_table, column=col2, operator=_COMP_WORD_TO_OP[op2_w], value=_parse_num(num2))
                intent["filter_groups"].append(FilterGroup(logic="OR", conditions=[cond1, cond2]))
                consumed.update({num1, num2})
                if col1_w:
                    consumed.add(col1_w)
                if col2_w:
                    consumed.add(col2_w)
                intent["or_resolved"] = True
                return

        val_or = re.search(
            r"\b(?:(\w+)\s+(?:is\s+)?|(?:in|from)\s+(?:(\w+)\s+)?)?"
            r"([\w'-]+(?:\s*,\s*[\w'-]+)*\s+or\s+[\w'-]+)\b",
            question,
            re.IGNORECASE,
        )
        if val_or:
            col_a, col_b, rhs = val_or.groups()
            col = None
            if col_a and col_a.lower() not in STOP_FILTER_VALUES:
                col = self._find_column_exact_or_alias(target_table, col_a)
            if not col and col_b and col_b.lower() not in STOP_FILTER_VALUES:
                col = self._find_column_exact_or_alias(target_table, col_b)

            raw_items = [x.strip() for x in re.split(r"\s*,\s*or\s+|\s+or\s+|\s*,\s*", rhs) if x.strip()]
            if not col and len(raw_items) >= 2:
                prefix_words = re.findall(r"\b\w+\b", question[:val_or.start()].lower())
                for pw in reversed(prefix_words[-3:]):
                    if pw in STOP_FILTER_VALUES:
                        continue
                    maybe = self._find_column_exact_or_alias(target_table, pw)
                    if maybe:
                        col = maybe
                        break

            resolved_items = []
            _CLAUSE_STOPS = {"and", "or", "not", "where", "with", "from", "order", "group", "limit", "having"}
            for item in raw_items:
                if (not col and item.lower() in STOP_FILTER_VALUES) or item.lower() in _CLAUSE_STOPS:
                    continue
                res = self._resolve_value_token(item, target_table, explicit_col=col)
                if res:
                    resolved_items.append(res)

            if len(resolved_items) == len(raw_items) and len(resolved_items) >= 2:
                t_col_pairs = {(r[0], r[1]) for r in resolved_items}
                if len(t_col_pairs) == 1:
                    t_name, c_name = next(iter(t_col_pairs))
                    intent["filters"].append(
                        FilterCondition(table=t_name, column=c_name, operator="IN", value=[r[2] for r in resolved_items])
                    )
                    intent["required_tables"].add(t_name)
                else:
                    conds = [FilterCondition(table=r[0], column=r[1], operator="=", value=r[2]) for r in resolved_items]
                    intent["filter_groups"].append(FilterGroup(logic="OR", conditions=conds))
                    for r in resolved_items:
                        intent["required_tables"].add(r[0])
                for item in raw_items:
                    consumed.add(item.lower())
                if col_a:
                    consumed.add(col_a.lower())
                if col_b:
                    consumed.add(col_b.lower())
                intent["or_resolved"] = True
                return

        if not intent.get("or_resolved"):
            intent["planning_error"] = (
                "Could not resolve both sides of the OR condition. Specify the column and values "
                "(e.g. 'students with marks over 90 or below 80' or 'orders with status pending or shipped')."
            )

    def _semantic_column_resolver(self, table: str, concept: str, matches: List[MatchResult], question: str) -> Optional[str]:
        concept_l = concept.lower()
        concept_sing = singularize(concept_l)
        col_cands = [m for m in matches if m.type == "column" and m.table == table]
        contextual = [
            m for m in col_cands
            if concept_l in m.token.lower() or concept_sing in m.token.lower()
        ]
        if contextual:
            contextual.sort(key=lambda m: (m.score, len(m.token)), reverse=True)
            return contextual[0].column

        resolver = ProjectionResolver()
        schema_elements = [{"type": m.type, "table": m.table, "column": m.column} for m in matches]
        candidates = resolver.resolve(table, concept, schema_elements, embeddings_engine=getattr(self, "embeddings_engine", None))
        if candidates:
            return candidates[0][0]

        t = self._get_table(table)
        if t:
            for c in t.columns:
                if concept_sing and concept_sing in c.name.lower():
                    return c.name
        return None

    def create_plan(self, matches: List[MatchResult], question: str) -> QueryPlan:
        relationship = re.search(
            r"\b(?:with|have|has)\s+(?:(no)\s+)?(\w+)(?:\s+records?)?(?=\s*[.!?]*$)",
            question, re.IGNORECASE,
        )
        aliases = {
            form
            for table in self.graph.schema.tables
            for form in word_forms(table.name)
        }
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

        if not target_table:
            matches_sorted = sorted(matches, key=lambda x: x.score, reverse=True)
            table_matches = [m for m in matches_sorted if m.type == "table"]
            if table_matches:
                target_table = table_matches[0].table
            else:
                col_matches = [m for m in matches_sorted if m.type == "column"]
                if col_matches:
                    target_table = col_matches[0].table

        if not target_table:
            return self._fallback_plan(matches, question)

        without_match = re.search(r"\bwithout\s+(\w+)", q_low)
        excluded_table = None
        if without_match:
            wt = without_match.group(1).lower()
            excluded_table = self._find_table_by_word(wt)
            if excluded_table and target_table == excluded_table:
                mentioned = self._mentioned_tables(q_low)
                mentioned.discard(excluded_table)
                if mentioned:
                    target_table = sorted(
                        mentioned,
                        key=lambda n: q_low.find(singularize(n)),
                    )[0]

        syntax = re.sub(r'"[^"]*"', '""', q_low)

        limit_match = re.search(r"\b(?:limit|top)\s+(\d+)\b", q_low)
        if not limit_match:
            limit_match = re.match(r"\s*(?:give me|show(?: me)?|list(?: me)?)\s+(\d+)\b", q_low)
        limit = int(limit_match[1]) if limit_match else None

        tokens = [t.strip() for t in re.split(r"\s+", q_low) if t.strip()]

        comparison_fields = set(re.findall(
            r"\b(\w+)\s*(?:>=|<=|!=|<>|[<>=]|\s+(?:is\s+)?(?:over|under|above|below|between|at least|at most)\b)",
            syntax,
        ))
        projection_tokens = []
        filter_tokens = []
        target_forms = word_forms(target_table) if target_table else set()

        table_words = set()
        for t in self.graph.schema.tables:
            table_words.update(word_forms(t.name))

        for token in tokens:
            if token in PROJECTION_WORDS and token not in comparison_fields:
                projection_tokens.append(token)
                continue
            if token in table_words:
                continue
            if token not in STOP_FILTER_VALUES and token not in target_forms:
                filter_tokens.append(token)

        mentioned_tables = self._mentioned_tables(q_low)
        if (q_low.startswith("show ") and target_table and not projection_tokens
                and not filter_tokens and len(mentioned_tables) <= 1 and limit is None
                and not re.search(r"\b(?:no|not|never|except|or|per|group|having)\b", syntax)):
            plan = QueryPlan(
                action="SELECT",
                select_columns=[{"table": target_table, "column": "*", "agg": None, "projected": False}],
                tables=[target_table],
                joins=[],
                filters=[],
                confidence_score=95.0,
            )
            plan.ml_metadata = {"query_intent": QueryIntent.LIST.value, "version": "3.0.0-rule"}
            return plan

        has_group_phrase = bool(re.search(
            r"\b(?:group(?:ed)?\s+by|per|for\s+each|in\s+each)\s+\w+",
            syntax,
        ))

        query_intent = QueryIntent.LIST
        if re.search(r"\bcount\b", q_low) or "how many" in q_low or re.search(r"\bnumber of\b", q_low):
            query_intent = QueryIntent.COUNT
        elif projection_tokens:
            query_intent = QueryIntent.PROJECTION
        elif filter_tokens:
            query_intent = QueryIntent.FILTER

        agg, agg_hint = self._detect_aggregate(q_low, target_table, matches, has_group_phrase=has_group_phrase)
        if agg == "COUNT":
            query_intent = QueryIntent.COUNT
        elif agg:
            query_intent = QueryIntent.AGGREGATE

        has_natural_having = bool(re.search(
            rf"\b(?:with|having)\s+(?:average|avg|mean|total|sum|min|minimum|max|maximum)\s+\w+\s+{_COMP_PHRASE_RE}",
            q_low,
        ))
        if agg in ("AVG", "SUM", "MIN", "MAX") and agg_hint and not has_natural_having and not has_group_phrase:
            equivalent = AGG_MEASURE_SYNONYMS.get(agg_hint, (agg_hint,))
            if not any(self._column_from_hint(target_table, name, matches) for name in equivalent):
                for match in matches:
                    if (
                        match.type == "column" and match.score >= 100 and match.column
                        and agg_hint in match.token.split() and len(match.token.split()) > 1
                    ):
                        target_table = match.table
                        break

        intent: Dict[str, Any] = {
            "target_table": target_table,
            "projection": [],
            "filters": [],
            "filter_groups": [],
            "group_by": [],
            "having": [],
            "required_tables": {target_table},
            "limit": limit,
            "sort": None,
            "consumed_values": {limit_match[1]} if limit_match else set(),
        }

        natural_having = self._resolve_having_natural(q_low, target_table, intent)
        if natural_having:
            agg = intent.get("agg_override", agg)
            query_intent = QueryIntent.AGGREGATE if agg != "COUNT" else QueryIntent.COUNT

        group_pair = None
        if not natural_having:
            group_pair = self._resolve_group_by(q_low, syntax, target_table, agg, agg_hint, matches, intent)
            if group_pair and not agg:
                agg = "COUNT"
                query_intent = QueryIntent.COUNT

        if intent.get("planning_error"):
            return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=intent["planning_error"])

        agg_col_picked = None
        if not natural_having:
            if group_pair:
                g_table, g_col = group_pair
                intent["group_by"] = [{"table": g_table, "column": g_col}]
                intent["projection"].append({"table": g_table, "column": g_col, "agg": None, "projected": True})
                if agg == "COUNT":
                    intent["projection"].append({"table": target_table, "column": "*", "agg": "COUNT", "projected": False})
                elif agg:
                    agg_col_picked = self._pick_aggregate_column(target_table, agg, agg_hint)
                    if agg_col_picked:
                        intent["projection"].append({"table": target_table, "column": agg_col_picked, "agg": agg, "projected": True})
                    else:
                        intent["planning_error"] = "Could not find a numeric column for this grouped aggregation."
                        return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=intent["planning_error"])
            else:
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
                    agg_col_picked = self._pick_aggregate_column(target_table, agg, agg_hint)
                    if agg_col_picked:
                        intent["projection"] = [
                            {"table": target_table, "column": agg_col_picked, "agg": agg, "projected": True}
                        ]

        if intent["group_by"] and not natural_having and re.search(r"\bhaving\b", syntax):
            self._resolve_explicit_having(q_low, target_table, agg, agg_col_picked, intent)
            if intent.get("planning_error"):
                return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=intent["planning_error"])

        self._resolve_without(q_low, target_table, intent)
        for ne in intent.get("not_exists", []):
            intent["required_tables"].discard(ne.get("child_table"))

        if len(mentioned_tables) > 1 and not intent.get("not_exists"):
            intent["required_tables"].update(mentioned_tables)

        col_matches = sorted([m for m in matches if m.type == "column"], key=lambda x: x.score, reverse=True)

        self._resolve_negation(question, q_low, syntax, target_table, col_matches, intent)
        if intent.get("planning_error"):
            return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=intent["planning_error"])

        self._resolve_in_and_or(question, q_low, syntax, target_table, col_matches, intent)
        if intent.get("planning_error"):
            return QueryPlan(tables=[target_table], select_columns=[], joins=[], planning_error=intent["planning_error"])

        dates_resolved = self._resolve_date_filters(q_low, target_table, intent)
        if not dates_resolved or re.search(r"\b(?:over|under|above|below)\b", q_low):
            self._resolve_comparison_filters(q_low, target_table, col_matches, intent)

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

        def _word_idx(haystack: str, needle: str) -> int:
            m_idx = re.search(r"\b" + re.escape(needle) + r"\b", haystack)
            return m_idx.start() if m_idx else -1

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
                if col_token == token:
                    continue
                col_idx = _word_idx(q_low, col_token)
                if col_idx == -1:
                    continue
                is_comp, t_val = self._get_compatible_value(m.table, m.column, token)
                if not is_comp:
                    continue
                dist = abs(col_idx - token_idx)
                if dist < min_dist:
                    min_dist, best_m, best_typed_val = dist, m, t_val
            if best_m and min_dist <= len(best_m.token) + 3:
                cond = FilterCondition(table=best_m.table, column=best_m.column, operator="=", value=best_typed_val)
                if not any(f.column == cond.column and f.value == cond.value for f in intent["filters"]):
                    intent["filters"].append(cond)
                    intent["required_tables"].add(best_m.table)

        is_single_entity_query = len(intent["required_tables"]) == 1 and target_table in intent["required_tables"]
        if intent.get("not_exists"):
            joins = []
        elif is_single_entity_query:
            joins = []
        else:
            joins = self.graph.get_joins_for_tables(
                intent["required_tables"], semantic_hints=list(intent["required_tables"])
            )

        if not agg:
            self._resolve_sort(q_low, target_table, matches, intent)

        if (not intent["filters"] and not intent["filter_groups"]
                and not joins and not intent.get("not_exists") and not intent["group_by"]):
            unresolved = re.search(r"\bin\s+([\w-]+)\s*[.!?]*$", q_low)
            if unresolved and unresolved[1] not in table_words:
                intent.setdefault("planning_error", "Please specify the column for the value after 'in'.")

        base_confidence = 85.0 if matches else 40.0
        unnecessary_joins = not is_single_entity_query and len(joins) > 3
        unknown_filter = (
            len(filter_tokens) > 0
            and not intent["filters"]
            and not intent["filter_groups"]
            and not intent["having"]
            and not intent["group_by"]
            and not agg
        )
        guessed_column = len(projection_tokens) > 0 and intent["projection"][0]["column"] == "*"

        if unnecessary_joins:
            base_confidence -= 30.0
        if unknown_filter:
            base_confidence -= 20.0
        if guessed_column:
            base_confidence -= 20.0

        join_conf = 1.0 if not joins else self.graph.calculate_join_confidence(intent["required_tables"], joins)

        count_keys = []
        if agg == "COUNT" and joins and not intent["group_by"]:
            primary = self._get_table(target_table)
            if primary:
                count_keys = [column.name for column in primary.columns if column.primary_key]

        plan = QueryPlan(
            action=agg if agg else "SELECT",
            count_keys=count_keys,
            select_columns=intent["projection"],
            tables=[target_table, *sorted(intent["required_tables"] - {target_table})],
            joins=joins,
            filters=intent["filters"],
            filter_groups=intent["filter_groups"],
            group_by=intent["group_by"],
            having=intent["having"],
            sort=intent["sort"],
            limit=intent["limit"],
            confidence_score=max(0.0, base_confidence),
            not_exists=intent.get("not_exists", []),
            planning_error=intent.get("planning_error"),
        )
        plan.ml_metadata = {
            "query_intent": query_intent.value,
            "version": "3.0.0-rule",
            "join_confidence": join_conf,
            "penalties": {
                "unnecessary_joins": unnecessary_joins,
                "unknown_filter": unknown_filter,
                "guessed_column": guessed_column,
            },
        }
        return plan

    def _fallback_plan(self, matches, question):
        from .planner import QueryPlanner
        return QueryPlanner(self.graph).create_plan(matches, question)


MLPlanner = RulePlanner
