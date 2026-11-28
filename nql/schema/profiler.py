from typing import Dict, List, Any
import logging

from sqlalchemy import text

logger = logging.getLogger(__name__)


class DatabaseProfiler:
    def __init__(self, executor, builder=None):
        """``executor`` is anything with ``.execute(sql) -> (rows, columns)``."""
        self.executor = executor
        self.builder = builder

    def profile(self, schema, schema_name=None) -> Dict[str, Dict[str, List[Any]]]:
        """Profile the database to support natural filtering.

        Returns ``{table: {column: [sample_values]}}`` for categorical columns
        (used by the matcher/planner), and additionally annotates the schema
        in-place with ``row_count``, ``sample_values`` and numeric ``min/max``.
        """
        profiles: Dict[str, Dict[str, List[Any]]] = {}
        for table in schema.tables:
            profiles[table.name] = {}
            relation = self.builder.relation(table.name, schema_name) if self.builder else table.name

            # Row count (cheap, helps entity tie-breaking & reports).
            try:
                rows, _ = self.executor.execute(text(f"SELECT COUNT(*) AS c FROM {relation}"))
                if rows:
                    table.row_count = int(list(rows[0].values())[0])
            except Exception as e:
                logger.debug(f"row count failed for {table.name}: {e}")

            for col in table.columns:
                name = self.builder.identifier(col.name) if self.builder else col.name
                type_up = col.type.upper()
                is_string = any(x in type_up for x in ["CHAR", "TEXT", "STRING", "ENUM"])
                is_numeric = any(x in type_up for x in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "DOUBLE"])
                is_date = any(x in type_up for x in ["DATE", "TIME"])

                # Categorical sampling (skip ids / very unique columns).
                if is_string and not col.primary_key and not col.unique and 'UUID' not in type_up:
                    try:
                        q = (f"SELECT {name}, COUNT(*) as nql_frequency FROM {relation} "
                             f"WHERE {name} IS NOT NULL GROUP BY {name} "
                             f"ORDER BY nql_frequency DESC LIMIT 25")
                        rows, _ = self.executor.execute(text(q))
                        values = [r[col.name] for r in rows if r[col.name] is not None]
                        if values:
                            profiles[table.name][col.name] = [str(v) for v in values]
                            col.sample_values = values[:25]
                    except Exception as e:
                        logger.debug(f"profile failed for {table.name}.{col.name}: {e}")

                # Numeric / date ranges (for natural comparison filters).
                if (is_numeric or is_date) and not col.primary_key:
                    try:
                        q = f"SELECT MIN({name}) AS mn, MAX({name}) AS mx FROM {relation}"
                        rows, _ = self.executor.execute(text(q))
                        if rows:
                            col.min_value = rows[0].get("mn")
                            col.max_value = rows[0].get("mx")
                    except Exception as e:
                        logger.debug(f"range failed for {table.name}.{col.name}: {e}")

        return profiles
