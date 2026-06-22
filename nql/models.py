from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Any, Optional
from enum import Enum


class QueryIntent(str, Enum):
    LIST = "list"
    PROJECTION = "projection"
    FILTER = "filter"
    AGGREGATE = "aggregate"
    COUNT = "count"

class OutputMode(str, Enum):
    AUTO = "auto"
    TABLE = "table"
    LIST = "list"
    JSON = "json"
    SQL = "sql"
    RAW = "raw"
    EXPLAIN = "explain"
    CHART = "chart"

class ColumnSchema(BaseModel):
    name: str
    type: str
    primary_key: bool = False
    foreign_key: Optional[str] = None
    aliases: List[str] = []

class TableSchema(BaseModel):
    name: str
    columns: List[ColumnSchema]
    aliases: List[str] = []
    schema_name: str = "public"

class DatabaseSchema(BaseModel):
    tables: List[TableSchema]
    schema_name: str = "public"
    hash: Optional[str] = None

class MatchResult(BaseModel):
    token: str
    table: Optional[str] = None
    column: Optional[str] = None
    score: float
    type: str  # 'table', 'column', 'value'
    reason: Optional[str] = None

class FilterCondition(BaseModel):
    column: str
    table: str
    operator: str
    value: Any

class QueryPlan(BaseModel):
    model_config = ConfigDict(extra='allow')
    
    action: str = "SELECT"
    select_columns: List[Dict[str, Any]] # {"table": "...", "column": "...", "agg": "...", "projected": bool}
    tables: List[str]
    joins: List[Dict[str, Any]] 
    filters: List[FilterCondition] = []
    sort: Optional[Dict[str, Any]] = None 
    limit: Optional[int] = None
    confidence_score: float = 0.0
    ml_metadata: Optional[Dict[str, Any]] = None

class SessionContext(BaseModel):
    """Phase 3/4 RC2-V2: Structured Session Context for absolute multi-turn determinism."""
    last_table: Optional[str] = None
    last_tables: List[str] = []
    last_columns: List[str] = []
    last_filters: List[FilterCondition] = []
    last_joins: List[Dict[str, Any]] = []
    last_sort: Optional[Dict[str, Any]] = None
    last_limit: Optional[int] = None
    last_question: Optional[str] = None
    last_sql: Optional[str] = None
    resolved_entities: List[Dict[str, Any]] = []

class ChatResponse(BaseModel):
    sql: str
    rows: List[Dict[str, Any]]
    confidence: float
    columns: List[str]
    error: Optional[str] = None
    clarification: Optional[Dict[str, Any]] = None
    explanation: Optional[str] = None
    session_id: Optional[str] = None
    matched_terms: List[MatchResult] = []
    execution_time_ms: float = 0.0
    confidence_details: Optional[Dict[str, float]] = None 
    output_mode: OutputMode = OutputMode.AUTO
    formatted_answer: Optional[str] = None
    data_shape: Optional[str] = None 
