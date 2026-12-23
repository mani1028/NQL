from typing import List, Optional, Dict, Any

from ..models import QueryPlan, PlanTrace, MatchResult


class QueryExplainer:
    """Translates query plans into structured, developer-facing explanations."""

    def build_trace(
        self,
        plan: QueryPlan,
        question: str = "",
        matches: Optional[List[MatchResult]] = None,
        confidence_details: Optional[Dict[str, float]] = None,
        sql: str = "",
    ) -> PlanTrace:
        ml_meta = getattr(plan, "ml_metadata", {}) or {}
        intent = ml_meta.get("query_intent", "list")

        primary = plan.tables[0] if plan.tables else None
        primary_conf = 0.0
        if primary and matches:
            table_scores = [m.score for m in matches if m.type == "table" and m.table == primary]
            if table_scores:
                primary_conf = min(max(table_scores[0] / 150.0, 0.0), 1.0)

        projections = []
        for sc in plan.select_columns:
            col = sc.get("column", "*")
            conf = 0.95 if col != "*" else 0.85
            if matches and col != "*":
                col_scores = [m.score for m in matches
                              if m.type == "column" and m.column == col and m.table == sc.get("table")]
                if col_scores:
                    conf = min(max(col_scores[0] / 150.0, 0.0), 1.0)
            projections.append({"table": sc.get("table"), "column": col, "confidence": round(conf, 2)})

        filters = [
            {"table": f.table, "column": f.column, "operator": f.operator, "value": f.value}
            for f in plan.filters
        ]
        filter_groups = [
            {
                "logic": g.logic,
                "conditions": [
                    {"table": c.table, "column": c.column, "operator": c.operator, "value": c.value}
                    for c in g.conditions
                ],
            }
            for g in (getattr(plan, "filter_groups", None) or [])
        ]
        having = [
            {"agg": h.agg, "table": h.table, "column": h.column, "operator": h.operator, "value": h.value}
            for h in (getattr(plan, "having", None) or [])
        ]

        agg = None
        for sc in plan.select_columns:
            if sc.get("agg"):
                agg = sc["agg"]
                break
        if not agg and plan.action in ("COUNT", "SUM", "AVG", "MIN", "MAX"):
            agg = plan.action

        return PlanTrace(
            query=question or None,
            intent=intent,
            primary_entity=primary,
            primary_entity_confidence=round(primary_conf, 2),
            projections=projections,
            filters=filters,
            filter_groups=filter_groups,
            group_by=getattr(plan, "group_by", []) or [],
            having=having,
            joins=plan.joins or [],
            sort=plan.sort,
            limit=plan.limit,
            aggregate=agg,
            not_exists=getattr(plan, "not_exists", []) or [],
            confidence=confidence_details or {},
            penalties=ml_meta.get("penalties", {}),
            generated_sql=sql or getattr(plan, "generated_sql", None),
            overall_confidence=round(
                (confidence_details or {}).get("coverage", 0.0) * 0.3
                + primary_conf * 0.3
                + (confidence_details or {}).get("planner", 0.5) * 0.4,
                3,
            ) if confidence_details else round(primary_conf, 3),
        )

    def explain(
        self,
        plan: QueryPlan,
        question: str = "",
        matches: Optional[List[MatchResult]] = None,
        confidence_details: Optional[Dict[str, float]] = None,
        sql: str = "",
    ) -> str:
        trace = self.build_trace(plan, question, matches, confidence_details, sql)
        if not plan.tables:
            return (
                "I couldn't identify the specific data you're looking for. "
                "Please try rephrasing with table names like 'students' or 'orders'."
            )
        return trace.format_text()
