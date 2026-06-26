from typing import List, Dict, Any, Optional
import json
from .models import OutputMode, QueryPlan

class ResultAnalyzer:
    """Analyzes the shape of SQL results to recommend formatting."""
    @staticmethod
    def get_shape(rows: List[Dict[str, Any]], columns: List[str]) -> str:
        if not rows:
            return "empty"
        if len(rows) == 1 and len(columns) == 1:
            return "single_value"
        if len(rows) > 1 and len(columns) == 1:
            return "single_column"
        if len(rows) == 1 and len(columns) > 1:
            return "single_record"
        return "table"

class ResponseFormatter:
    """Formats SQL results into human-readable answers with beautiful terminal output."""
    
    @staticmethod
    def _format_table_ascii(columns: List[str], rows: List[Dict[str, Any]], max_width: int = 40) -> str:
        """Lightweight ASCII table generator."""
        if not rows: return ""
        
        # Calculate widths
        widths = {col: len(str(col)) for col in columns}
        data_rows = []
        for row in rows[:50]: # Limit to 50 for performance
            row_data = []
            for col in columns:
                val = str(row.get(col, ""))
                if len(val) > max_width: val = val[:max_width-3] + "..."
                widths[col] = max(widths[col], len(val))
                row_data.append(val)
            data_rows.append(row_data)
            
        # Build Table
        header = " | ".join(col.ljust(widths[col]) for col in columns)
        divider = "-+-".join("-" * widths[col] for col in columns)
        
        lines = [header, divider]
        for row in data_rows:
            lines.append(" | ".join(val.ljust(widths[col]) for i, val in enumerate(row)))
            
        return "\n".join(lines)

    @staticmethod
    def _format_csv(columns: List[str], rows: List[Dict[str, Any]]) -> str:
        import csv
        import io
        if not columns and rows:
            columns = list(rows[0].keys())
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in columns})
        return buf.getvalue().strip()

    @staticmethod
    def _format_markdown(columns: List[str], rows: List[Dict[str, Any]]) -> str:
        if not columns and rows:
            columns = list(rows[0].keys())
        if not columns:
            return "_No results._"
        header = "| " + " | ".join(columns) + " |"
        divider = "| " + " | ".join("---" for _ in columns) + " |"
        lines = [header, divider]
        for row in rows:
            cells = [str(row.get(c, "")).replace("|", "\\|") for c in columns]
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines)

    @staticmethod
    def format(
        question: str, 
        rows: List[Dict[str, Any]], 
        columns: List[str], 
        plan: QueryPlan,
        mode: OutputMode = OutputMode.AUTO
    ) -> str:
        shape = ResultAnalyzer.get_shape(rows, columns)
        q_low = question.lower()
        
        if mode == OutputMode.JSON:
            return json.dumps(rows, indent=2, default=str)
        if mode == OutputMode.SQL:
            return f"```sql\n{getattr(plan, 'generated_sql', 'N/A')}\n```"
        if mode == OutputMode.CSV:
            return ResponseFormatter._format_csv(columns, rows)
        if mode == OutputMode.MARKDOWN:
            return ResponseFormatter._format_markdown(columns, rows)
        
        if not rows:
            return "No results found for your query."

        # Smart Auto-Formatting
        if shape == "single_value":
            val = list(rows[0].values())[0]
            if isinstance(val, (int, float)):
                formatted_val = f"{val:,.2f}" if isinstance(val, float) else f"{val:,}"
            else:
                formatted_val = str(val)
                
            if "how many" in q_low or "count" in q_low:
                entity = plan.tables[0] if plan.tables else "records"
                return f"There are {formatted_val} {entity}."
            if "average" in q_low or "avg" in q_low:
                return f"The average is {formatted_val}."
            return formatted_val

        if shape == "single_column":
            col_name = columns[0]
            items = [str(row[col_name]) for row in rows[:15]]
            ans = f"Found {len(rows)} {col_name}(s):\n\n"
            ans += "\n".join([f" • {i}" for i in items])
            if len(rows) > 15:
                ans += f"\n\n... and {len(rows)-15} more."
            return ans

        if shape == "single_record":
            ans = "Here is the record I found:\n"
            ans += "─" * 40 + "\n"
            for k, v in rows[0].items():
                label = k.replace('_', ' ').title()
                ans += f"{label:15}: {v}\n"
            return ans

        # Default Table Output
        summary = f"I found {len(rows)} results. Displaying the top matches below:\n\n"
        table = ResponseFormatter._format_table_ascii(columns, rows)
        return summary + table
