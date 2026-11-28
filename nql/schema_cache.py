import hashlib
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Optional

from .models import DatabaseSchema

logger = logging.getLogger(__name__)


class SchemaCache:
    def __init__(self, cache_dir: str = "cache", namespace: str = ""):
        self.cache_dir = Path(cache_dir)
        self.namespace = namespace

    def _get_path(self, schema_name: str) -> Path:
        digest = hashlib.sha256(f"{self.namespace}\x00{schema_name}".encode()).hexdigest()
        return self.cache_dir / f"schema-{digest}.json"

    def save(self, schema: DatabaseSchema):
        path = self._get_path(schema.schema_name)
        temp_path = None
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.cache_dir, mode="w", encoding="utf-8", delete=False) as temp:
                temp_path = Path(temp.name)
                json.dump({"hash": schema.hash, "data": schema.model_dump(mode="json")}, temp)
            os.replace(temp_path, path)
        except OSError:
            logger.debug("The NQL schema cache could not be written.", exc_info=True)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def load(self, schema_name: str, current_hash: str) -> Optional[DatabaseSchema]:
        try:
            with self._get_path(schema_name).open(encoding="utf-8") as file:
                payload = json.load(file)
            if payload.get("hash") == current_hash:
                return DatabaseSchema.model_validate(payload["data"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
        return None
