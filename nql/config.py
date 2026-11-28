from pydantic import BaseModel, Field
from typing import Any, Callable, List, Optional

class Config(BaseModel):
    """Configuration for the NQL engine."""
    model_config = {"arbitrary_types_allowed": True, "validate_assignment": True}

    default_limit: int = Field(default=100, gt=0)
    max_limit: int = Field(default=1000, gt=0)
    query_timeout: int = Field(default=5, gt=0)
    max_rows_per_query: int = Field(default=1000, gt=0)

    # Optional domain plugins (opt-in synonyms/resolvers). Empty by default so
    # the core stays free of hardcoded domain vocabulary.
    plugins: List[Any] = []
    
    # Confidence Tiers
    confidence_auto: float = 0.85
    confidence_confirm: float = 0.65
    confidence_clarify: float = 0.45
    
    # Multi-Schema & Multi-Tenancy (Phase 1 RC)
    # SaaS Template Architecture
    public_schema: Optional[str] = None
    tenant_template_schema: Optional[str] = None
    
    # Never accept arbitrary schema names from users. 
    schema_resolver: Optional[Callable[[str], Optional[str]]] = None
    
    # Semantic backend: "auto" | "lexical" | "model2vec" | "fastembed"
    #                    | "transformer" | "llm"
    # "auto" picks the most capable INSTALLED backend, always falling back to the
    # fully-offline lexical backend so the engine works with zero downloads.
    semantic_backend: str = "auto"

    # Optional trusted adapter for translation or model-assisted question normalization.
    question_normalizer: Optional[Callable[[str], str]] = None

    # Features
    enable_profiler: bool = True
    enable_cache: bool = True
    enable_memory: bool = True
    enable_explain: bool = True
    enable_logging: bool = True
    enable_embeddings: bool = True
    
    # Versions (Phase 9 RC)
    model_version: str = "3.1.0"
    plugin_version: str = "1.0.0"
    
    # Paths
    cache_dir: str = "cache"
    log_path: str = "query_logs.jsonl"
    
    # Context
    max_session_history: int = 10
    max_sessions: int = Field(default=1000, gt=0)
