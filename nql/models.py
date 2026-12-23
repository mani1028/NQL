from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Any, Optional
from enum import Enum


class QueryIntent(str, Enum):
    LIST = "list"
    PROJECTION = "projection"
    FILTER = "filter"
    AGGREGATE = "aggregate"
    COUNT = "count"
    SORT = "sort"
    LIMIT = "limit"


class OutputMode(str, Enum):
    AUTO = "auto"
    TABLE = "table"
    LIST = "list"
    JSON = "json"
    CSV = "csv"
    MARKDOWN = "markdown"
    SQL = "sql"
    RAW = "raw"
    EXPLAIN = "explain"
    CHART = "chart"


class ColumnSchema(BaseModel):
    name: str
    type: str
    primary_key: bool = False
    foreign_key: Optional[str] = None
    nullable: bool = True
    unique: bool = False
    aliases: List[str] = []
    sample_values: List[Any] = []
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None


class ForeignKeySchema(BaseModel):
    columns: List[str]
    referred_schema: Optional[str] = None
    referred_table: str
    referred_columns: List[str]


class TableSchema(BaseModel):
    name: str
    columns: List[ColumnSchema]
    aliases: List[str] = []
    schema_name: str = "public"
    foreign_keys: List[ForeignKeySchema] = []
    indexes: List[List[str]] = []
    unique_constraints: List[List[str]] = []
    row_count: Optional[int] = None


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


class FilterGroup(BaseModel):
    """A boolean group of filter conditions (e.g. OR across conditions)."""
    logic: str = "OR"  # "OR" or "AND"
    conditions: List[FilterCondition] = []


class HavingCondition(BaseModel):
    """A HAVING aggregate predicate on a grouped query."""
    agg: str
    table: str
    column: str
    operator: str
    value: Any


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra='allow')

    action: str = "SELECT"
    planning_error: Optional[str] = None
    count_keys: List[str] = []
    select_columns: List[Dict[str, Any]]  # {"table": "...", "column": "...", "agg": "...", "projected": bool}
    tables: List[str]
    joins: List[Dict[str, Any]]
    filters: List[FilterCondition] = []
    filter_groups: List[FilterGroup] = []
    group_by: List[Dict[str, str]] = []
    having: List[HavingCondition] = []
    sort: Optional[Dict[str, Any]] = None
    limit: Optional[int] = None
    confidence_score: float = 0.0
    ml_metadata: Optional[Dict[str, Any]] = None
    # Anti-join: rows in base table with no matching row in child (e.g. "students without attendance").
    not_exists: List[Dict[str, Any]] = []


class PlanTrace(BaseModel):
    """Structured, developer-facing explanation of how a query was planned."""
    query: Optional[str] = None
    intent: str = "list"
    primary_entity: Optional[str] = None
    primary_entity_confidence: float = 0.0
    projections: List[Dict[str, Any]] = []
    filters: List[Dict[str, Any]] = []
    filter_groups: List[Dict[str, Any]] = []
    group_by: List[Dict[str, str]] = []
    having: List[Dict[str, Any]] = []
    joins: List[Dict[str, Any]] = []
    sort: Optional[Dict[str, Any]] = None
    limit: Optional[int] = None
    aggregate: Optional[str] = None
    not_exists: List[Dict[str, Any]] = []
    confidence: Dict[str, float] = {}
    penalties: Dict[str, bool] = {}
    generated_sql: Optional[str] = None
    overall_confidence: float = 0.0

    def to_viewer_json(self) -> Dict[str, Any]:
        """Developer-facing trace format for tooling / debug UIs."""
        intent_conf = self.confidence.get("planner", self.overall_confidence)
        out: Dict[str, Any] = {
            "query": self.query,
            "intent": {"type": self.intent.upper(), "confidence": round(intent_conf, 3)},
            "entity": {
                "table": self.primary_entity,
                "score": self.primary_entity_confidence,
            },
            "projection": [
                {"column": p.get("column", "*"), "table": p.get("table"), "score": p.get("confidence", 1.0)}
                for p in self.projections
            ] or [{"column": "*", "score": 1.0}],
            "filters": [
                {"column": f.get("column"), "table": f.get("table"),
                 "operator": f.get("operator"), "value": f.get("value"), "score": 0.96}
                for f in self.filters
            ],
            "filter_groups": self.filter_groups,
            "group_by": self.group_by,
            "having": self.having,
            "joins": self.joins,
            "not_exists": self.not_exists,
            "aggregate": self.aggregate,
            "sort": self.sort,
            "limit": self.limit,
            "sql": self.generated_sql,
            "overall_confidence": round(self.overall_confidence, 3),
            "confidence_details": self.confidence,
            "penalties": self.penalties,
        }
        return out

    def format_text(self) -> str:
        lines = ["Planner reasoning:", ""]
        lines.append(f"✓ Intent: {self.intent.title()}")
        if self.primary_entity:
            conf = f" ({self.primary_entity_confidence:.2f})" if self.primary_entity_confidence else ""
            lines.append(f"✓ Primary entity: {self.primary_entity}{conf}")
        if self.projections:
            for p in self.projections:
                col = p.get("column", "*")
                conf = f" ({p.get('confidence', 0):.2f})" if p.get("confidence") else ""
                lines.append(f"✓ Projection: {col}{conf}")
        else:
            lines.append("✓ Projection: * (all columns)")
        if self.filters:
            for f in self.filters:
                lines.append(f"✓ Filter: {f.get('table')}.{f.get('column')} {f.get('operator')} {f.get('value')}")
        if self.filter_groups:
            for g in self.filter_groups:
                logic = g.get("logic", "OR")
                parts = [f"{c.get('table')}.{c.get('column')} {c.get('operator')} {c.get('value')}"
                         for c in g.get("conditions", [])]
                sep = f" {logic} "
                lines.append(f"✓ Filter group ({logic}): {sep.join(parts)}")
        if not self.filters and not self.filter_groups:
            lines.append("✓ Filters: None")
        if self.not_exists:
            for ne in self.not_exists:
                lines.append(f"✓ Anti-join: no matching row in {ne.get('child_table')}")
        elif self.joins:
            for j in self.joins:
                lines.append(f"✓ Join: {j.get('left')} = {j.get('right')}")
        else:
            lines.append("✓ Joins: Not required")
        if self.aggregate:
            lines.append(f"✓ Aggregate: {self.aggregate}")
        if self.group_by:
            cols = ", ".join(f"{g.get('table')}.{g.get('column')}" for g in self.group_by)
            lines.append(f"✓ Group by: {cols}")
        if self.having:
            for h in self.having:
                lines.append(f"✓ Having: {h.get('agg')}({h.get('table')}.{h.get('column')}) {h.get('operator')} {h.get('value')}")
        if self.sort:
            lines.append(f"✓ Sort: {self.sort.get('column')} {self.sort.get('direction', 'ASC')}")
        if self.limit:
            lines.append(f"✓ Limit: {self.limit}")
        if self.confidence:
            parts = ", ".join(f"{k}={v:.2f}" for k, v in self.confidence.items())
            lines.append(f"✓ Confidence: {parts}")
        if self.generated_sql:
            lines.append("")
            lines.append("✓ Generated SQL:")
            lines.append(self.generated_sql)
        return "\n".join(lines)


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
    plan_trace: Optional[Dict[str, Any]] = None
    ml_metadata: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None
    matched_terms: List[MatchResult] = []
    execution_time_ms: float = 0.0
    confidence_details: Optional[Dict[str, float]] = None
    output_mode: OutputMode = OutputMode.AUTO
    formatted_answer: Optional[str] = None
    data_shape: Optional[str] = None
