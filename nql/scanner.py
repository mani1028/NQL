from sqlalchemy import create_engine, inspect
from .models import DatabaseSchema, TableSchema, ColumnSchema
from typing import Optional, List, Dict
import re
import hashlib

def generate_aliases(name: str) -> List[str]:
    """Generate human-friendly aliases for a table/column identifier.

    Handles snake_case and CamelCase, and adds naive plural/singular variants so
    that "students"/"student" and "userName"/"user name" all match.
    """
    aliases = set()
    words = [w for w in re.split(r'_|(?=[A-Z])|\s+', name) if w]
    clean_name = " ".join(w.lower() for w in words).strip()
    if not clean_name:
        return []
    aliases.add(clean_name)
    # Plural / singular variants of the whole phrase.
    if clean_name.endswith("s"):
        aliases.add(clean_name[:-1])
    else:
        aliases.add(clean_name + "s")
    # Last-word singular/plural (e.g. "order items" -> "order item").
    if " " in clean_name:
        head, _, last = clean_name.rpartition(" ")
        if last.endswith("s"):
            aliases.add(f"{head} {last[:-1]}")
        else:
            aliases.add(f"{head} {last}s")
    return list(aliases)

class SchemaScanner:
    def __init__(self, connection_url: str):
        self.connection_url = connection_url
        self.engine = create_engine(connection_url)

    def _get_dialect_schema(self, schema_name: Optional[str]) -> Optional[str]:
        """Handles dialect-specific schema naming (e.g. SQLite doesn't use 'public')."""
        if self.engine.dialect.name == "sqlite" and schema_name == "public":
            return None
        return schema_name

    def get_schema_hash(self, schema_name: Optional[str] = None) -> str:
        """Generates a stable hash of the specified database schema."""
        inspector = inspect(self.engine)
        fingerprint = []
        
        target_schema = self._get_dialect_schema(schema_name)
        
        # Sort for stable hashing
        table_names = sorted(inspector.get_table_names(schema=target_schema))
        for table_name in table_names:
            fingerprint.append(f"t:{table_name}")
            columns = sorted(inspector.get_columns(table_name, schema=target_schema), key=lambda x: x['name'])
            for col in columns:
                fingerprint.append(f"c:{col['name']}:{col['type']}")
        
        return hashlib.sha256(",".join(fingerprint).encode()).hexdigest()

    def build_context_string(self, schema: DatabaseSchema) -> str:
        """Generates a rich, human-readable summary of the schema for the intent planner."""
        lines = [f"DATABASE: {self.engine.url.database or 'Connected DB'}", f"TABLES: {len(schema.tables)}", ""]
        
        for table in schema.tables:
            lines.append(f"\nTABLE: {table.name}")
            for col in table.columns:
                pk = " [PK]" if col.primary_key else ""
                fk = f" → {col.foreign_key}" if col.foreign_key else ""
                lines.append(f"  - {col.name}: {col.type}{pk}{fk}")
                
        return "\n".join(lines)

    def list_schemas(self) -> List[str]:
        """Lists all available schemas in the database."""
        inspector = inspect(self.engine)
        return inspector.get_schema_names()

    def scan(self, schema_name: Optional[str] = None) -> DatabaseSchema:
        """Introspects the specified schema."""
        inspector = inspect(self.engine)
        tables = []
        
        target_schema = self._get_dialect_schema(schema_name)
        
        for table_name in inspector.get_table_names(schema=target_schema):
            columns = []
            pk_cols = inspector.get_pk_constraint(table_name, schema=target_schema).get('constrained_columns', [])
            fks = inspector.get_foreign_keys(table_name, schema=target_schema)
            
            fk_map = {}
            for fk in fks:
                # Store full table.col path
                ref_schema = fk.get('referred_schema') or target_schema
                for col_name, ref_col in zip(fk['constrained_columns'], fk['referred_columns']):
                    fk_map[col_name] = f"{ref_schema}.{fk['referred_table']}.{ref_col}" if ref_schema else f"{fk['referred_table']}.{ref_col}"

            # Indexes & unique constraints (best-effort; varies by dialect).
            indexes: List[List[str]] = []
            unique_constraints: List[List[str]] = []
            try:
                for idx in inspector.get_indexes(table_name, schema=target_schema):
                    cols = [c for c in (idx.get('column_names') or []) if c]
                    if cols:
                        indexes.append(cols)
            except Exception:
                pass
            try:
                for uc in inspector.get_unique_constraints(table_name, schema=target_schema):
                    cols = [c for c in (uc.get('column_names') or []) if c]
                    if cols:
                        unique_constraints.append(cols)
            except Exception:
                pass
            unique_cols = {c for uc in unique_constraints for c in uc}

            for col in inspector.get_columns(table_name, schema=target_schema):
                columns.append(ColumnSchema(
                    name=col['name'],
                    type=str(col['type']),
                    primary_key=col['name'] in pk_cols,
                    foreign_key=fk_map.get(col['name']),
                    nullable=bool(col.get('nullable', True)),
                    unique=col['name'] in unique_cols,
                    aliases=generate_aliases(col['name'])
                ))
            
            tables.append(TableSchema(
                name=table_name,
                columns=columns,
                aliases=generate_aliases(table_name),
                schema_name=schema_name or "default",
                indexes=indexes,
                unique_constraints=unique_constraints
            ))
            
        return DatabaseSchema(
            tables=tables, 
            schema_name=schema_name or "default", 
            hash=self.get_schema_hash(schema_name)
        )
