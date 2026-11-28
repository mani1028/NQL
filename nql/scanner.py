from sqlalchemy import create_engine, inspect
from .models import DatabaseSchema, TableSchema, ColumnSchema, ForeignKeySchema
from typing import List, Optional
import re
import hashlib
import json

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
    return sorted(aliases)

class SchemaScanner:
    def __init__(self, connection_url: str, engine=None):
        self.connection_url = connection_url
        self.engine = engine if engine is not None else create_engine(connection_url)

    def _get_dialect_schema(self, schema_name: Optional[str]) -> Optional[str]:
        """Handles dialect-specific schema naming (e.g. SQLite doesn't use 'public')."""
        if self.engine.dialect.name == "sqlite" and schema_name == "public":
            return None
        return schema_name

    def get_schema_hash(self, schema_name: Optional[str] = None) -> str:
        """Generates a stable hash of the specified database schema."""
        inspector = inspect(self.engine)
        target_schema = self._get_dialect_schema(schema_name)
        fingerprint = []
        for name in sorted(inspector.get_table_names(schema=target_schema)):
            columns = inspector.get_columns(name, schema=target_schema)
            fingerprint.append({
                "name": name,
                "columns": [(c["name"], str(c["type"]), c.get("nullable")) for c in columns],
                "primary_key": inspector.get_pk_constraint(name, schema=target_schema),
                "foreign_keys": self._foreign_keys(inspector, name, target_schema),
                "indexes": self._constraints(inspector, "get_indexes", name, target_schema),
                "unique": self._constraints(inspector, "get_unique_constraints", name, target_schema),
            })
        return hashlib.sha256(json.dumps(fingerprint, sort_keys=True, default=str).encode()).hexdigest()

    def _foreign_keys(self, inspector, table, schema):
        options = {"postgresql_ignore_search_path": True} if self.engine.dialect.name == "postgresql" else {}
        return inspector.get_foreign_keys(table, schema=schema, **options)

    @staticmethod
    def _constraints(inspector, method, table, schema):
        try:
            return getattr(inspector, method)(table, schema=schema)
        except NotImplementedError:
            return []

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
            foreign_keys = []
            fk_map = {}
            for fk in self._foreign_keys(inspector, table_name, target_schema):
                local = fk["constrained_columns"]
                referred = fk["referred_columns"]
                if not local or len(local) != len(referred) or not all(local) or not all(referred):
                    continue
                ref_schema = fk.get("referred_schema") or target_schema
                foreign_keys.append(ForeignKeySchema(
                    columns=local, referred_schema=ref_schema, referred_table=fk["referred_table"],
                    referred_columns=referred,
                ))
                for col, ref_col in zip(local, referred):
                    ref = f'{fk["referred_table"]}.{ref_col}'
                    fk_map[col] = f"{ref_schema}.{ref}" if ref_schema else ref

            indexes = [
                [c for c in idx.get("column_names", []) if c]
                for idx in self._constraints(inspector, "get_indexes", table_name, target_schema)
            ]
            unique_constraints = [
                uc["column_names"]
                for uc in self._constraints(inspector, "get_unique_constraints", table_name, target_schema)
                if uc.get("column_names")
            ]
            unique_cols = {uc[0] for uc in unique_constraints if len(uc) == 1}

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
                foreign_keys=foreign_keys,
                indexes=[idx for idx in indexes if idx],
                unique_constraints=unique_constraints
            ))
            
        return DatabaseSchema(
            tables=tables, 
            schema_name=schema_name or "default", 
            hash=self.get_schema_hash(schema_name)
        )
