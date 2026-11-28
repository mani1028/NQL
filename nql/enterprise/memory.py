from collections import OrderedDict
from threading import RLock
from typing import Optional
import re
from ..models import QueryPlan, SessionContext

class QueryRewriter:
    """Follow-up Query Rewriter (generic, schema-agnostic).

    Expands short refinement fragments like "only names", "just emails" or
    "highest marks" into a full query against the last queried table, so
    multi-turn drill-downs work without any hardcoded domain vocabulary.
    """

    #: Words that signal the user is refining the previous query.
    FOLLOWUP_PREFIXES = ("only", "just", "and", "with", "also", "show only")

    @classmethod
    def is_followup(cls, question: str, context: SessionContext) -> bool:
        words = question.strip().lower().split()
        if not context.last_table or not words:
            return False
        normalized = " ".join(words)
        if any(normalized == p or normalized.startswith(p + " ") for p in cls.FOLLOWUP_PREFIXES):
            return True
        return len(words) <= 2 and words[0] not in {
            "show", "list", "get", "find", "display", "count", "select", "fetch"
        }

    @classmethod
    def rewrite(cls, question: str, context: SessionContext) -> str:
        if not cls.is_followup(question, context):
            return question

        # Strip a leading refinement word, then anchor to the last table.
        body = question.strip()
        for p in cls.FOLLOWUP_PREFIXES:
            if body.lower().startswith(p + " "):
                body = body[len(p) + 1:]
                break

        # If the fragment already references the table, keep as-is.
        entity = re.escape(context.last_table.lower().rstrip("s"))
        if entity and re.search(rf"\b{entity}s?\b", body.lower()):
            return question

        return f"show {context.last_table} {body}".strip()

class SessionManager:
    """
    RC2-V2: Refactored SessionManager using Query Context V2 and Rewriter.
    """
    def __init__(self, max_history: int = 10, max_sessions: int = 1000):
        self.sessions = OrderedDict()
        self.max_history = max_history
        self.max_sessions = max_sessions
        self._lock = RLock()

    def get_context(self, session_id) -> SessionContext:
        with self._lock:
            context = self.sessions.get(session_id)
            if context is None:
                return SessionContext()
            self.sessions.move_to_end(session_id)
            return context.model_copy(deep=True)

    def update_context(self, session_id, plan: QueryPlan, question: str):
        """Updates the structured context with the latest plan."""
        table = plan.tables[0] if plan.tables else None
        context = SessionContext(
            last_table=table, last_tables=plan.tables,
            last_columns=[p["column"] for p in plan.select_columns],
            last_joins=plan.joins, last_filters=plan.filters, last_sort=plan.sort,
            last_limit=plan.limit, last_question=question,
            last_sql=getattr(plan, "generated_sql", None),
        )
        with self._lock:
            self.sessions[session_id] = context
            self.sessions.move_to_end(session_id)
            if len(self.sessions) > self.max_sessions:
                self.sessions.popitem(last=False)

    def merge_context(self, session_id, current_plan: QueryPlan, context: Optional[SessionContext] = None) -> QueryPlan:
        """Conservative context inheritance for genuine follow-ups only.

        A follow-up is a query that continues with the SAME primary entity (or
        names no entity at all). When the user switches to a different primary
        table we treat it as a new topic and inherit nothing — this prevents
        filters/sorts from one entity leaking into an unrelated query.
        """
        ctx = context if context is not None else self.get_context(session_id)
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
        if current_plan.limit is None:
            current_plan.limit = ctx.last_limit

        return current_plan

    def clear_session(self, session_id):
        with self._lock:
            self.sessions.pop(session_id, None)
