from sqlalchemy import text
from typing import Dict, List, Any
import logging

logger = logging.getLogger(__name__)

class DatabaseProfiler:
    def __init__(self, executor):
        """
        executor should be an instance capable of running queries safely, 
        e.g., QueryExecutor or direct SQLAlchemy engine connection.
        """
        self.executor = executor
        
    def profile(self, schema) -> Dict[str, Dict[str, List[Any]]]:
        """
        Profiles the database to extract sample categorical values.
        Returns a dictionary: { table_name: { column_name: [val1, val2, ...] } }
        """
        profiles = {}
        for table in schema.tables:
            profiles[table.name] = {}
            for col in table.columns:
                # Only profile likely categorical columns (strings, not too long, not PK)
                if col.primary_key or 'ID' in col.name.upper() or 'UUID' in col.type.upper():
                    continue
                    
                is_string = any(x in col.type.upper() for x in ["CHAR", "TEXT", "STRING"])
                if is_string:
                    try:
                        # Extract top 10 most common values
                        query = f"SELECT {col.name}, COUNT(*) as c FROM {table.name} WHERE {col.name} IS NOT NULL GROUP BY {col.name} ORDER BY c DESC LIMIT 10"
                        rows, _ = self.executor.execute(query)
                        
                        values = [str(r[col.name]) for r in rows if r[col.name]]
                        if values:
                            profiles[table.name][col.name] = values
                    except Exception as e:
                        logger.warning(f"Failed to profile {table.name}.{col.name}: {e}")
                        
        return profiles
