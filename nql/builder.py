from .models import QueryPlan
from typing import List

class SQLBuilder:
    def build(self, plan: QueryPlan) -> str:
        if not plan.tables:
            return ""

        # Use the target table (usually the first one in the list or the one from select_columns)
        # as the base for the FROM clause.
        base_table = plan.tables[0]
        if plan.select_columns:
            base_table = plan.select_columns[0].get('table', base_table)

        # SELECT
        # Use DISTINCT if we have joins to avoid duplicate rows from 1:M relationships
        select_clause = "SELECT DISTINCT " if plan.joins else "SELECT "
        if not plan.select_columns:
            select_clause += f"{base_table}.*"
        else:
            cols = []
            for sc in plan.select_columns:
                table = sc.get('table')
                column = sc.get('column')
                agg = sc.get('agg')
                
                if column == "*":
                    col_str = f"{agg}(*)" if agg else f"{table}.*"
                else:
                    col_str = f"{table}.{column}"
                    if agg:
                        col_str = f"{agg}({col_str})"
                
                if col_str not in cols:
                    cols.append(col_str)
            select_clause += ", ".join(cols)

        # FROM
        from_clause = f" FROM {base_table}"
        
        # JOINs (RC2 Refactored: Intelligent table inclusion)
        join_clause = ""
        included_tables = {base_table}
        
        # We might need multiple passes or a more robust walk if joins are complex
        # but for shortest-path trees, this simple greedy approach usually works.
        remaining_joins = list(plan.joins)
        added_in_pass = True
        while remaining_joins and added_in_pass:
            added_in_pass = False
            for i in range(len(remaining_joins) - 1, -1, -1):
                j = remaining_joins[i]
                l_table = j['left'].split('.')[0]
                r_table = j['right'].split('.')[0]
                
                target_table = None
                join_cond = None
                
                if l_table in included_tables and r_table not in included_tables:
                    target_table = r_table
                    join_cond = f"{j['left']} = {j['right']}"
                elif r_table in included_tables and l_table not in included_tables:
                    target_table = l_table
                    join_cond = f"{j['right']} = {j['left']}"
                
                if target_table:
                    join_clause += f" JOIN {target_table} ON {join_cond}"
                    included_tables.add(target_table)
                    remaining_joins.pop(i)
                    added_in_pass = True

        # WHERE
        where_clause = ""
        if plan.filters:
            conds = []
            for f in plan.filters:
                # Ensure the filter table is actually included in the query
                if f.table not in included_tables:
                    continue

                if f.operator.upper() == "BETWEEN" and isinstance(f.value, list) and len(f.value) == 2:
                    val1 = f"'{f.value[0]}'" if isinstance(f.value[0], str) and not str(f.value[0]).isdigit() else f.value[0]
                    val2 = f"'{f.value[1]}'" if isinstance(f.value[1], str) and not str(f.value[1]).isdigit() else f.value[1]
                    conds.append(f"{f.table}.{f.column} BETWEEN {val1} AND {val2}")
                else:
                    val = f.value
                    if isinstance(val, str) and not str(val).isdigit():
                        val = f"'{val}'"
                    conds.append(f"{f.table}.{f.column} {f.operator} {val}")
            if conds:
                where_clause = " WHERE " + " AND ".join(conds)

        # NOT EXISTS (anti-join): e.g. "students without attendance"
        for ne in getattr(plan, "not_exists", []) or []:
            child = ne.get("child_table")
            child_col = ne.get("child_column")
            parent = ne.get("parent_table", base_table)
            parent_col = ne.get("parent_column", "id")
            sub = (
                f"NOT EXISTS (SELECT 1 FROM {child} "
                f"WHERE {child}.{child_col} = {parent}.{parent_col})"
            )
            if where_clause:
                where_clause += f" AND {sub}"
            else:
                where_clause = f" WHERE {sub}"

        # GROUP BY
        group_by_clause = ""
        aggs = [sc for sc in plan.select_columns if sc.get('agg')]
        non_aggs = [sc for sc in plan.select_columns if not sc.get('agg')]
        if aggs and non_aggs:
            group_cols = [f"{sc.get('table')}.{sc.get('column')}" for sc in non_aggs if sc.get('column') != '*']
            if group_cols:
                group_by_clause = " GROUP BY " + ", ".join(group_cols)

        # ORDER BY
        order_by_clause = ""
        if plan.sort:
            if plan.sort['table'] in included_tables:
                order_by_clause = f" ORDER BY {plan.sort['table']}.{plan.sort['column']} {plan.sort['direction']}"

        # LIMIT
        if plan.limit:
            limit_clause = f" LIMIT {plan.limit}"
        else:
            limit_clause = " LIMIT 100"

        return f"{select_clause}{from_clause}{join_clause}{where_clause}{group_by_clause}{order_by_clause}{limit_clause}"
