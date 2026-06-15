from ..models import QueryPlan

class QueryExplainer:
    """Translates SQL query plans into natural language explanations."""
    def explain(self, plan: QueryPlan) -> str:
        if not plan.tables:
            return "I couldn't identify the specific data you're looking for. Please try rephrasing with table names like 'students' or 'employees'."

        # Action & Entity
        tables_str = " and ".join([f"'{t}'" for t in plan.tables])
        
        # Primary Intent
        if plan.action == "COUNT":
            intro = f"I am counting the total number of records in {tables_str}."
        elif plan.action == "SUM":
            intro = f"I am calculating the total sum from {tables_str}."
        elif plan.action == "AVG":
            intro = f"I am calculating the average value from {tables_str}."
        else:
            intro = f"I am retrieving information from {tables_str}."

        # Selection
        selection = ""
        if plan.select_columns:
            cols = [f"'{c.get('column')}'" for c in plan.select_columns if c.get('column') != '*']
            if cols:
                selection = f" Specifically, I'm looking at {', '.join(cols)}."

        # Relationships
        relations = ""
        if plan.joins:
            relations = f" I have automatically connected these tables based on their database relationships."

        # Filters (Simplified for readability)
        filters = ""
        if plan.filters:
            filter_parts = []
            for f in plan.filters:
                op_map = {"=": "is", ">": "is greater than", "<": "is less than", "LIKE": "matches"}
                op_text = op_map.get(f.operator, f.operator)
                filter_parts.append(f"where '{f.column}' {op_text} '{f.value}'")
            filters = f" I am only including records {' and '.join(filter_parts)}."

        # Limit
        limit = ""
        if plan.limit:
            limit = f" I've limited the display to the first {plan.limit} results."

        # Final Assembly
        full_explanation = f"{intro}{selection}{relations}{filters}{limit}"
        
        # Add Semantic context if available
        ml_meta = getattr(plan, 'ml_metadata', {}) or {}
        decisions = ml_meta.get('match_decisions', [])
        if decisions:
            match_str = ", ".join([f"'{d['token']}' → {d['mapped_to']}" for d in decisions[:2]])
            full_explanation += f" (Note: I matched {match_str})."

        return full_explanation
