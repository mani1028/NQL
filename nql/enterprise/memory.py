from typing import Dict, Optional, List, Any
import re
from ..models import QueryPlan, SessionContext, FilterCondition

class QueryRewriter:
    """
    Phase 7: Follow-up Query Rewriter.
    Converts fragments like 'only names' -> 'show school names' using context.
    """
    
    # Update 2: Column Intent Engine
    COLUMN_INTENT_ALIASES = {
        "school id": "school_id",
        "school ids": "school_id",
        "school name": "name",
        "school names": "name",
        "director names": "name",
        "principal name": "name",
        "student names": "name",
        "ids": "id",
        "names": "name",
        "emails": "email",
        "phones": "phone"
    }

    @staticmethod
    def rewrite(question: str, context: SessionContext) -> str:
        q_low = question.lower()
        
        # If no context, nothing to rewrite
        if not context.last_table:
            return question

        # Detect fragments that imply context continuation
        fragments = ["only", "show", "active", "just", "and", "with"]
        is_fragment = any(q_low.startswith(f) for f in fragments) or len(q_low.split()) < 3
        
        if is_fragment:
            # 1. Expand generic 'only ids' -> 'show {last_table} ids'
            for key, val in QueryRewriter.COLUMN_INTENT_ALIASES.items():
                if q_low == key or q_low == f"only {key}":
                    return f"show {context.last_table} {key}"
            
            # 2. Handle 'active ones' or just 'active'
            if "active" in q_low and "show" not in q_low:
                return f"show active {context.last_table}"

            # 3. Simple noun/adjective append
            # If the user just typed 'only names', prepend the last table
            if q_low.startswith("only "):
                return f"show {context.last_table} {q_low}"
        
        return question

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
        """
        Structural merging logic (context inheritance).
        """
        ctx = self.get_context(session_id)
        
        # If current plan has no tables, inherit last ones
        if not current_plan.tables and ctx.last_tables:
            current_plan.tables = ctx.last_tables
            current_plan.joins = ctx.last_joins
        
        # Handle subset merging
        if current_plan.tables and ctx.last_tables:
            if set(current_plan.tables).issubset(set(ctx.last_tables)) or set(ctx.last_tables).issubset(set(current_plan.tables)):
                current_plan.tables = list(set(current_plan.tables + ctx.last_tables))
                
                # Merge joins
                all_j = ctx.last_joins + current_plan.joins
                uj = []
                s = set()
                for j in all_j:
                    k = tuple(sorted([j['left'], j['right']]))
                    if k not in s:
                        s.add(k); uj.append(j)
                current_plan.joins = uj
                
                # Merge filters
                current_f_cols = {(f.table, f.column) for f in current_plan.filters}
                for f in ctx.last_filters:
                    if (f.table, f.column) not in current_f_cols:
                        current_plan.filters.append(f)
                        
                if not current_plan.sort: current_plan.sort = ctx.last_sort
                if not current_plan.limit: current_plan.limit = ctx.last_limit

        return current_plan

    def clear_session(self, session_id: str):
        self.sessions[session_id] = SessionContext()
