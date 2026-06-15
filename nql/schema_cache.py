import json
import os
from typing import Optional, Dict, Any
from .models import DatabaseSchema

class SchemaCache:
    def __init__(self, cache_dir: str = "cache"):
        self.cache_dir = cache_dir
        if not os.path.exists(self.cache_dir):
            os.makedirs(self.cache_dir, exist_ok=True)

    def _get_path(self, schema_name: str) -> str:
        # Clean schema name for filename
        safe_name = "".join([c if c.isalnum() else "_" for c in schema_name])
        return os.path.join(self.cache_dir, f"{safe_name}.json")

    def save(self, schema: DatabaseSchema):
        payload = {
            "hash": schema.hash,
            "schema_name": schema.schema_name,
            "data": schema.model_dump()
        }
        with open(self._get_path(schema.schema_name), 'w') as f:
            json.dump(payload, f, indent=2)

    def load(self, schema_name: str, current_hash: str) -> Optional[DatabaseSchema]:
        path = self._get_path(schema_name)
        if not os.path.exists(path):
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
                if data.get("hash") != current_hash:
                    return None # Cache is stale
                return DatabaseSchema.model_validate(data.get("data"))
        except Exception:
            return None
