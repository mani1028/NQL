from typing import Dict, Optional, List, Any
import re
from ..models import QueryPlan, SessionContext, FilterCondition

class QueryRewriter:
    """Follow-up Query Rewriter (generic, schema-agnostic).

    Expands short refinement fragments like "only names", "just emails" or
    "highest marks" into a full query against the last queried table, so
    multi-turn drill-downs work without any hardcoded domain vocabulary.
    """

    #: Words that signal the user is refining the previous query.
    FOLLOWUP_PREFIXES = ("only", "just", "and", "with", "also", "show only")

    @staticmethod
    def rewrite(question: str, context: SessionContext) -> str:
        q = question.strip()
        q_low = q.lower()

        if not context.last_table:
            return question

        words = q_low.split()
        starts_followup = any(q_low.startswith(p) for p in QueryRewriter.FOLLOWUP_PREFIXES)
        # Explicit query verbs signal a brand-new, self-contained query.
        new_query_verb = words and words[0] in {"show", "list", "get", "find",
                                                "display", "count", "select", "fetch"}
        # A fragment is a refinement: starts with a follow-up word, or is a very
        # short phrase that does not begin with a query verb.
        is_fragment = starts_followup or (len(words) <= 2 and not new_query_verb)

        if not is_fragment:
            return question

        # Strip a leading refinement word, then anchor to the last table.
        body = q_low
        for p in QueryRewriter.FOLLOWUP_PREFIXES:
            if body.startswith(p + " "):
                body = body[len(p) + 1:]
                break

        # If the fragment already references the table, keep as-is.
        if context.last_table.lower() in body or context.last_table.rstrip("s").lower() in body:
            return question

        return f"show {context.last_table} {body}".strip()

class SessionManager:
    """
    RC2-V2: Refactored SessionManager using Query Context V2 and Rewriter.
    """
    def __init__(self, max_history: int = 10):
        self.sessions: Dict[str, SessionContext] = {}
        self.max_history = max_history

    def get_context(self, session_id: str) -> SessionContext:
        if session_id not in self.sessions:
            self.sessions[session_id] = SessionContext()
        return self.sessions[session_id]

    def update_context(self, session_id: str, plan: QueryPlan, question: str):
        """Updates the structured context with the latest plan."""
        ctx = self.get_context(session_id)
        
        if plan.tables:
            ctx.last_table = plan.tables[0]
            ctx.last_tables = list(set(ctx.last_tables + plan.tables))
        
        # Update columns
        new_cols = [sc.get('column') for sc in plan.select_columns if sc.get('column')]
        if new_cols:
            ctx.last_columns = new_cols

        # Update joins
        all_joins = ctx.last_joins + plan.joins
        unique_joins = []
        seen = set()
        for j in all_joins:
            k = tuple(sorted([j['left'], j['right']]))
            if k not in seen:
                seen.add(k); unique_joins.append(j)
        ctx.last_joins = unique_joins
        
        # Update Filters
        new_f_cols = {(f.table, f.column) for f in plan.filters}
        ctx.last_filters = [f for f in ctx.last_filters if (f.table, f.column) not in new_f_cols] + plan.filters
        
        if plan.sort: ctx.last_sort = plan.sort
        if plan.limit: ctx.last_limit = plan.limit
            
        ctx.last_question = question
        ctx.last_sql = plan.generated_sql if hasattr(plan, 'generated_sql') else None

    def merge_context(self, session_id: str, current_plan: QueryPlan) -> QueryPlan:
        """Conservative context inheritance for genuine follow-ups only.

        A follow-up is a query that continues with the SAME primary entity (or
        names no entity at all). When the user switches to a different primary
        table we treat it as a new topic and inherit nothing — this prevents
        filters/sorts from one entity leaking into an unrelated query.
        """
        ctx = self.get_context(session_id)
        if not ctx.last_table:
            return current_plan

        current_primary = current_plan.tables[0] if current_plan.tables else None
        is_followup = current_primary is None or current_primary == ctx.last_table
        if not is_followup:
            return current_plan

        # Inherit tables/joins only when the current plan didn't resolve its own.
        if not current_plan.tables and ctx.last_tables:
            current_plan.tables = list(ctx.last_tables)
            current_plan.joins = list(ctx.last_joins)

        # Inherit filters only for tables actually present in the current plan.
        current_f_cols = {(f.table, f.column) for f in current_plan.filters}
        for f in ctx.last_filters:
            if f.table in current_plan.tables and (f.table, f.column) not in current_f_cols:
                current_plan.filters.append(f)

        if not current_plan.sort:
            current_plan.sort = ctx.last_sort
        if not current_plan.limit:
            current_plan.limit = ctx.last_limit

        return current_plan

    def clear_session(self, session_id: str):
        self.sessions[session_id] = SessionContext()
