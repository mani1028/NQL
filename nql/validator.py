import re
from typing import List

from .models import DatabaseSchema, QueryPlan


class SQLValidator:
    """Validate plan fields before they reach the SQL compiler."""

    AGGREGATES = {"COUNT", "SUM", "AVG", "MIN", "MAX"}
    FILTER_OPERATORS = {
        "=", "!=", "<>", ">", ">=", "<", "<=",
        "LIKE", "NOT LIKE", "BETWEEN", "IS", "IS NOT", "IN", "NOT IN",
    }
    HAVING_OPERATORS = {"=", "!=", "<>", ">", ">=", "<", "<="}

    def __init__(self, schema: DatabaseSchema):
        self.valid_columns = {table.name: {c.name for c in table.columns} for table in schema.tables}

    def validate(self, sql: str, plan: QueryPlan) -> List[str]:
        if not re.match(r"\s*SELECT\b", sql, re.IGNORECASE):
            return ["Only SELECT queries are allowed."]
        return self.validate_plan(plan)

    def validate_plan(self, plan: QueryPlan) -> List[str]:
        errors = []
        if plan.action.upper() not in self.AGGREGATES | {"SELECT"} or not plan.tables:
            return ["A SELECT plan must reference at least one table."]

        def check_column(table, name, wildcard=False):
            if table not in self.valid_columns:
                errors.append(f"Unknown table: {table}")
            elif name not in self.valid_columns[table] and not (wildcard and name == "*"):
                errors.append(f"Unknown column: {table}.{name}")

        def check_filter(f):
            check_column(f.table, f.column)
            if f.operator not in self.FILTER_OPERATORS:
                errors.append("Unsupported filter operator.")
            elif f.operator == "BETWEEN" and (
                not isinstance(f.value, (list, tuple)) or len(f.value) != 2 or None in f.value
            ):
                errors.append("BETWEEN requires two non-null values.")
            elif f.operator in ("IN", "NOT IN") and (
                not isinstance(f.value, (list, tuple)) or len(f.value) == 0 or any(v is None for v in f.value)
            ):
                errors.append(f"{f.operator} requires a non-empty list of non-null values.")
            elif f.value is None and f.operator not in ("=", "!=", "<>", "IS", "IS NOT"):
                errors.append("This filter cannot compare to NULL.")
            elif f.operator in ("IS", "IS NOT") and f.value is not None:
                errors.append("IS and IS NOT require NULL.")

        for table in plan.tables:
            if table not in self.valid_columns:
                errors.append(f"Unknown table: {table}")

        for projection in plan.select_columns:
            name = projection.get("column")
            check_column(projection.get("table"), name, wildcard=True)
            aggregate = projection.get("agg")
            if aggregate and (aggregate not in self.AGGREGATES or (name == "*" and aggregate != "COUNT")):
                errors.append("Invalid aggregate.")

        for f in plan.filters:
            check_filter(f)

        for group in plan.filter_groups:
            if (group.logic or "").upper() not in ("AND", "OR"):
                errors.append("Filter group logic must be AND or OR.")
            if not group.conditions:
                errors.append("Filter group must contain at least one condition.")
            for cond in group.conditions:
                check_filter(cond)

        for grp in plan.group_by:
            check_column(grp.get("table"), grp.get("column"))

        has_group = bool(plan.group_by) or (
            any(p.get("agg") for p in plan.select_columns)
            and any(not p.get("agg") and p.get("column") != "*" for p in plan.select_columns)
        )
        for h in plan.having:
            agg = (h.agg or "").upper()
            if agg not in self.AGGREGATES:
                errors.append("Invalid HAVING aggregate.")
            check_column(h.table, h.column, wildcard=(agg == "COUNT"))
            if h.operator not in self.HAVING_OPERATORS:
                errors.append("Unsupported HAVING operator.")
            if h.value is None or isinstance(h.value, bool) or not isinstance(h.value, (int, float)):
                errors.append("HAVING requires a numeric comparison value.")
            if not has_group:
                errors.append("HAVING requires a GROUP BY clause.")

        for join in plan.joins:
            for pair in [join, *join.get("additional", ())]:
                for side in ("left", "right"):
                    table, separator, column = pair.get(side, "").rpartition(".")
                    if separator:
                        check_column(table, column)
                    else:
                        errors.append("Invalid join reference.")

        base = plan.select_columns[0].get("table") if plan.select_columns else plan.tables[0]
        for key in plan.count_keys:
            check_column(base, key)
        for anti in plan.not_exists:
            parent = anti.get("parent_table", base)
            child = anti.get("child_table")
            check_column(parent, anti.get("parent_column", "id"))
            check_column(child, anti.get("child_column"))
            for pair in anti.get("additional", ()):
                check_column(parent, pair.get("parent_column"))
                check_column(child, pair.get("child_column"))

        if plan.sort:
            sort_agg = plan.sort.get("agg")
            if sort_agg and sort_agg not in self.AGGREGATES:
                errors.append("Invalid sort aggregate.")
            check_column(plan.sort.get("table"), plan.sort.get("column"), wildcard=(sort_agg == "COUNT"))
            if plan.sort.get("direction") not in ("ASC", "DESC"):
                errors.append("Invalid sort direction.")
        return errors
