from sqlalchemy import bindparam, text
from sqlalchemy.dialects.sqlite import dialect as sqlite_dialect

from .models import QueryPlan


class SQLBuilder:
    """Compile a schema-validated plan into a parameterized SELECT."""

    def __init__(self, dialect=None):
        self.dialect = dialect or sqlite_dialect()

    def identifier(self, name):
        quoted = self.dialect.identifier_preparer.quote(name)
        if self.dialect.paramstyle in ("format", "pyformat"):
            quoted = quoted.replace("%%", "%")
        # SQLAlchemy's TextClause recognizes colon placeholders inside identifiers.
        return quoted.replace(":", r"\:")

    def relation(self, table, schema=None):
        name = self.identifier(table)
        return f"{self.identifier(schema)}.{name}" if schema else name

    def build(self, plan: QueryPlan, schema=None) -> str:
        if not plan.tables:
            return ""
        return self.display(self.compile(plan, schema))

    def display(self, statement):
        sql = str(statement.compile(dialect=self.dialect, compile_kwargs={"literal_binds": True}))
        if self.dialect.paramstyle in ("format", "pyformat"):
            sql = sql.replace("%%", "%")
        return sql

    def compile(self, plan: QueryPlan, schema=None):
        def column(table, name):
            return f"{self.identifier(table)}.{self.identifier(name)}"

        params = []

        def parameter(value):
            key = f"nql_value_{len(params)}"
            params.append(bindparam(key, value))
            return f":{key}"

        def compile_filter(f, included_tables):
            if f.table not in included_tables:
                raise ValueError("A filter has no join path to the primary table.")
            field = column(f.table, f.column)
            if f.operator == "BETWEEN":
                lower, upper = f.value
                return f"{field} BETWEEN {parameter(lower)} AND {parameter(upper)}"
            if f.operator in ("IN", "NOT IN"):
                placeholders = ", ".join(parameter(v) for v in f.value)
                return f"{field} {f.operator} ({placeholders})"
            if f.value is None:
                op = "IS NOT" if f.operator in ("!=", "<>", "IS NOT") else "IS"
                return f"{field} {op} NULL"
            return f"{field} {f.operator} {parameter(f.value)}"

        base = plan.tables[0] if plan.tables else plan.select_columns[0]["table"]
        if plan.select_columns and not plan.group_by:
            base = plan.select_columns[0]["table"]

        columns = []
        selected = set()
        used_labels = {
            p["column"] for p in plan.select_columns if p["column"] != "*" and not p.get("agg")
        }
        seen_labels = set()
        for projection in plan.select_columns:
            table, name = projection["table"], projection["column"]
            agg = projection.get("agg")
            field = "*" if name == "*" and agg else (
                f"{self.identifier(table)}.*" if name == "*" else column(table, name)
            )
            expression = f"{agg}({field})" if agg else field
            if expression in selected:
                continue
            selected.add(expression)
            if not agg and name != "*":
                if name in seen_labels:
                    label = f"{table}_{name}"
                    while label in used_labels:
                        label += "_"
                    used_labels.add(label)
                    expression += f" AS {self.identifier(label)}"
                seen_labels.add(name)
            columns.append(expression)

        group_cols = []
        seen_group = set()
        for grp in plan.group_by:
            expr = column(grp["table"], grp["column"])
            if expr not in seen_group:
                seen_group.add(expr)
                group_cols.append(expr)
        if any(p.get("agg") for p in plan.select_columns):
            for p in plan.select_columns:
                if not p.get("agg") and p["column"] != "*":
                    expr = column(p["table"], p["column"])
                    if expr not in seen_group:
                        seen_group.add(expr)
                        group_cols.append(expr)

        has_group_by = bool(group_cols)
        distinct = "DISTINCT " if (plan.joins and not has_group_by) else ""
        projection_sql = ", ".join(columns) or f"{self.identifier(base)}.*"
        if plan.count_keys and not has_group_by:
            projection_sql = ", ".join(column(base, key) for key in plan.count_keys)
        parts = [f"SELECT {distinct}{projection_sql} FROM {self.relation(base, schema)}"]

        included = {base}
        remaining = list(reversed(plan.joins))
        while remaining:
            for join in remaining:
                left = join["left"].rsplit(".", 1)
                right = join["right"].rsplit(".", 1)
                if (left[0] in included) == (right[0] in included):
                    continue
                if right[0] in included:
                    left, right = right, left
                conditions = [f"{column(*left)} = {column(*right)}"]
                for pair in join.get("additional", ()):
                    conditions.append(
                        f'{column(*pair["left"].rsplit(".", 1))} = '
                        f'{column(*pair["right"].rsplit(".", 1))}'
                    )
                parts.append(
                    f'JOIN {self.relation(right[0], schema)} ON {" AND ".join(conditions)}'
                )
                included.add(right[0])
                remaining.remove(join)
                break
            else:
                break

        conditions = [compile_filter(f, included) for f in plan.filters]
        for group in plan.filter_groups:
            logic = group.logic.upper()
            compiled_group = [compile_filter(c, included) for c in group.conditions]
            if compiled_group:
                conditions.append("(" + f" {logic} ".join(compiled_group) + ")")

        for anti in plan.not_exists:
            child = anti["child_table"]
            parent = anti.get("parent_table", base)
            if parent not in included:
                raise ValueError("An exclusion has no join path to the primary table.")
            predicates = [
                f'{column(child, anti["child_column"])} = '
                f'{column(parent, anti.get("parent_column", "id"))}'
            ]
            for pair in anti.get("additional", ()):
                predicates.append(
                    f'{column(child, pair["child_column"])} = '
                    f'{column(parent, pair["parent_column"])}'
                )
            conditions.append(
                f'NOT EXISTS (SELECT 1 FROM {self.relation(child, schema)} '
                f'WHERE {" AND ".join(predicates)})'
            )
        if conditions:
            parts.append("WHERE " + " AND ".join(conditions))

        if group_cols:
            for grp in plan.group_by:
                if grp["table"] not in included:
                    raise ValueError("A GROUP BY column has no join path to the primary table.")
            parts.append("GROUP BY " + ", ".join(group_cols))

        if plan.having:
            having_clauses = []
            for h in plan.having:
                if h.table not in included:
                    raise ValueError("A HAVING clause has no join path to the primary table.")
                agg = h.agg.upper()
                field = "*" if h.column == "*" and agg == "COUNT" else column(h.table, h.column)
                having_clauses.append(f"{agg}({field}) {h.operator} {parameter(h.value)}")
            parts.append("HAVING " + " AND ".join(having_clauses))

        if plan.sort:
            if plan.sort["table"] not in included:
                raise ValueError("The sort has no join path to the primary table.")
            sort_agg = plan.sort.get("agg")
            if sort_agg:
                field = "*" if plan.sort["column"] == "*" and sort_agg == "COUNT" else column(plan.sort["table"], plan.sort["column"])
                sort_expr = f"{sort_agg}({field})"
            else:
                sort_expr = column(plan.sort["table"], plan.sort["column"])
            parts.append(f'ORDER BY {sort_expr} {plan.sort["direction"]}')

        required = set(plan.tables) | {p["table"] for p in plan.select_columns}
        if not required.issubset(included):
            raise ValueError("A required table has no join path to the primary table.")

        limit = plan.limit if plan.limit is not None else 100
        query = " ".join(parts)
        if plan.count_keys and not has_group_by:
            query = f"SELECT COUNT(*) FROM ({query}) AS nql_counted"
        return text(f"{query} LIMIT {int(limit)}").bindparams(*params)
