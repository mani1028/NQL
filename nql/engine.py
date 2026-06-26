from .scanner import SchemaScanner
from .matcher import SemanticMatcher
from .graph import RelationshipGraph
from .ml_planner import MLPlanner
from .builder import SQLBuilder
from .executor import QueryExecutor
from .models import ChatResponse, DatabaseSchema, MatchResult, OutputMode
from .command_parser import CommandParser
from .response_formatter import ResponseFormatter, ResultAnalyzer
from .enterprise.memory import SessionManager, QueryRewriter
from .enterprise.explanation import QueryExplainer
from .enterprise.monitoring import ProductionMonitor
from .enterprise.plugins import registry
from .confidence import ConfidenceEngine
from .validator import SQLValidator
from .schema_cache import SchemaCache
from .config import Config
from typing import Optional, Dict, Any, Union, List
import uuid
import json
import os
import datetime
import time
import re
from sqlalchemy import text

from nql.plugins.plugin_manager import PluginManager
from nql.schema.embeddings import SemanticEmbeddings
from nql.schema.profiler import DatabaseProfiler
from nql.query.projection_resolver import ProjectionResolver
from nql.query.ambiguity import AmbiguityClarifier

monitor = ProductionMonitor()

# Off-schema / general-knowledge questions that must never produce SQL.
_OFF_TOPIC_PATTERNS = (
    r"\bwhat is the weather\b",
    r"\bweather like\b",
    r"\btell me a joke\b",
    r"\bwho won (the )?\w+",
    r"\bworld cup\b",
    r"\btoday's weather\b",
)


class ERPBot:
    def __init__(self, connection_url: str, config: Optional[Config] = None):
        self.connection_url = connection_url
        self.config = config or Config()
        self.plugin_manager = PluginManager()
        if hasattr(self.config, 'plugins') and self.config.plugins:
            for p in self.config.plugins:
                self.plugin_manager.register(p)

        self.scanner = SchemaScanner(connection_url)
        self.cache = SchemaCache(self.config.cache_dir)
        self.executor = QueryExecutor(connection_url, max_rows=self.config.max_rows_per_query)
        self.builder = SQLBuilder()
        self.memory = SessionManager(max_history=self.config.max_session_history)
        self.explainer = QueryExplainer()
        
        self.profiler = DatabaseProfiler(self.executor)
        self.embeddings = SemanticEmbeddings(backend=self.config.semantic_backend)
        self.projection_resolver = ProjectionResolver()
        self.clarifier = AmbiguityClarifier()
        self._schema_instances: Dict[str, Dict[str, Any]] = {}
        
        # 1. Load Public Schema (Management/Global data)
        self._init_schema(self.config.public_schema)
        
        # 2. Load Tenant Template Schema (The "Golden" Structure)
        if self.config.tenant_template_schema:
            self._init_schema(self.config.tenant_template_schema)

    def register_plugin(self, plugin):
        self.plugin_manager.register(plugin)

    def bootstrap_all_schemas(self):
        """Deprecated in favor of Template Architecture. Use tenant_template_schema instead."""
        pass

    def _init_schema(self, schema_name: Optional[str]):
        key = schema_name or "default"
        if key in self._schema_instances:
            return
        version_fingerprint = f"{self.config.model_version}:{self.config.plugin_version}"
        current_hash = f"{version_fingerprint}:{self.scanner.get_schema_hash(schema_name)}"
        schema = self.cache.load(key, current_hash) if self.config.enable_cache else None
        if not schema:
            schema = self.scanner.scan(schema_name)
            schema.hash = current_hash 
            if self.config.enable_cache: self.cache.save(schema)
        

        # Profile schema to extract sample values
        profile_data = self.profiler.profile(schema) if self.config.enable_profiler else {}
        
        # Initialize graph and matcher with profile data
        graph = RelationshipGraph(schema)
        plugin_synonyms = self.plugin_manager.get_all_synonyms() if self.plugin_manager else {}
        matcher = SemanticMatcher(schema, data_profile=profile_data, synonyms=plugin_synonyms)
        
        # Build embeddings index for semantic search
        if self.config.enable_embeddings:
            self.embeddings.index_schema(matcher.elements)

        planner = MLPlanner(graph)
        planner.embeddings_engine = self.embeddings
        planner.data_profile = profile_data
        validator = SQLValidator(schema)
        self._schema_instances[key] = {
            "schema": schema, 
            "graph": graph, 
            "matcher": matcher, 
            "planner": planner, 
            "validator": validator
        }

    def ask(self, question: str, session_id: Optional[str] = None, tenant_id: Optional[str] = None, execute: bool = True, explain: bool = False, debug: bool = False) -> ChatResponse:
        start_perf = time.perf_counter()
        session_id = session_id or str(uuid.uuid4())
        
        
        public_inst = self._schema_instances.get("public") or next(iter(self._schema_instances.values()))
        active_tenant_schema = None
        if tenant_id and self.config.schema_resolver:
            active_tenant_schema = self.config.schema_resolver(tenant_id)

        # SaaS Match Strategy: Always search Template if context is active, else Public
        if active_tenant_schema and self.config.tenant_template_schema:
            inst = self._schema_instances[self.config.tenant_template_schema]
        elif active_tenant_schema:
            # No template configured: initialize and use the tenant's own schema.
            self._init_schema(active_tenant_schema)
            inst = self._schema_instances.get(active_tenant_schema, public_inst)
        else:
            inst = public_inst

        # Standard pipeline...
        ctx = self.memory.get_context(session_id)
        

        rewritten_question = QueryRewriter.rewrite(question, ctx)
        working_q, output_mode = CommandParser.parse(rewritten_question)

        if self._is_off_topic(working_q):
            return ChatResponse(
                sql="", rows=[], confidence=0.0, columns=[],
                error="I couldn't relate your question to the connected database.",
                session_id=session_id,
            )
        
        matches = inst["matcher"].match(working_q)
        
        # RC2-V2: Cross-Schema Search fallback
        # If tenant search yields nothing, try public schema (might be a management question)
        if not matches and inst != public_inst:
            matches = public_inst["matcher"].match(working_q)
            if matches: inst = public_inst # Switch to public instance if match found there

        
        # Phase C: Ambiguity Checking (targeted, not trigger-happy).
        if matches:
            clarification_options = self._detect_concept_ambiguity(matches, working_q)
            if clarification_options:
                return ChatResponse(
                    sql="", rows=[], confidence=0.0, columns=[], 
                    error=None, session_id=session_id,
                    clarification=self.clarifier.generate_clarification_response(working_q, clarification_options)
                )

        if not matches and not ctx.last_table:
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[], error="No relevant entities found.", session_id=session_id)

        if not ctx.last_table and not self._has_schema_grounding(working_q, matches, inst["schema"]):
            return ChatResponse(
                sql="", rows=[], confidence=0.0, columns=[],
                error="I couldn't relate your question to the connected database.",
                session_id=session_id,
            )
        
        plan = inst["planner"].create_plan(matches, working_q)

        # Multi-turn: inherit prior tables/joins/filters/sort for follow-ups.
        if self.config.enable_memory:
            plan = self.memory.merge_context(session_id, plan)
        
        # Dynamic Schema Injection
        sql = self.builder.build(plan)
        
        # Phase 1: Connect Validator
        validation_errors = inst["validator"].validate(sql, plan)
        if validation_errors:
            return ChatResponse(sql=sql, rows=[], confidence=0.0, columns=[], error=f"SQL Validation failed: {' '.join(validation_errors)}", session_id=session_id)
        
        if active_tenant_schema and inst != public_inst:
            if self.scanner.engine.dialect.name == "postgresql":
                sql = f"SET search_path TO {active_tenant_schema}, {self.config.public_schema}; {sql}"
            # For SQLite, we assume tables exist in the current session

        # Confidence Calculation (honest, multi-factor + coverage).
        matcher_score = max([m.score for m in matches]) if matches else 0.0
        ml_meta = getattr(plan, 'ml_metadata', {}) or {}
        planner_conf = float(getattr(plan, 'confidence_score', 50.0)) / 100.0
        join_conf = ml_meta.get('join_confidence', 1.0)
        # Words covered by STRONG matches (exact names/aliases/synonyms, score
        # >= 100). Weak fuzzy hits are intentionally excluded so false positives
        # don't inflate coverage.
        strong_words = set()
        for m in matches:
            if m.score >= 100.0:
                strong_words.update(re.findall(r"\b\w+\b", (m.token or "").lower()))

        coverage = self._token_coverage(working_q, plan, strong_words)
        confidence = ConfidenceEngine.calculate(matcher_score, planner_conf, join_conf, coverage)

        # Confidence gate: if none of the meaningful tokens were resolved, we did
        # not actually understand the question — don't emit a bogus query.
        if coverage == 0.0 and not ctx.last_table:
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                error="Could not confidently map your question to the database.",
                                session_id=session_id)

        # Execution
        rows, columns = [], []
        if execute: 
            try:
                rows, columns = self.executor.execute(sql)
            except Exception as e:
                return ChatResponse(sql=sql, rows=[], confidence=0.0, columns=[], error=f"Execution error: {str(e)}", session_id=session_id)

        # Persist context for follow-up questions.
        if self.config.enable_memory:
            try:
                plan.generated_sql = sql
                self.memory.update_context(session_id, plan, working_q)
            except Exception:
                pass
        
        conf_details = {"matcher": round(matcher_score, 2), "planner": round(planner_conf, 3),
                        "join": round(join_conf, 3), "coverage": round(coverage, 3)}
        want_explain = explain or output_mode == OutputMode.EXPLAIN
        trace = None
        exp_text = None
        if want_explain or self.config.enable_explain or debug:
            trace = self.explainer.build_trace(
                plan, question=working_q, matches=matches,
                confidence_details=conf_details, sql=sql,
            )
            exp_text = trace.format_text() if (want_explain or self.config.enable_explain) else None

        formatted_answer = ResponseFormatter.format(question=working_q, rows=rows, columns=columns, plan=plan, mode=output_mode)
        elapsed_ms = round((time.perf_counter() - start_perf) * 1000, 2)
        
        return ChatResponse(
            sql=sql, rows=rows, confidence=confidence, columns=columns, 
            explanation=exp_text,
            plan_trace=(
                trace.to_viewer_json() if trace and debug
                else trace.model_dump() if trace and (want_explain or self.config.enable_explain)
                else None
            ),
            session_id=session_id, 
            formatted_answer=formatted_answer, output_mode=output_mode,
            execution_time_ms=elapsed_ms,
            confidence_details=conf_details,
            matched_terms=matches if debug else [],
            ml_metadata=ml_meta if debug else None
        )

    def _detect_concept_ambiguity(self, matches, working_q):
        """Clarify only when a single requested concept maps equally well to
        columns in MULTIPLE tables AND the user did not name a primary table.

        Example: "director names" -> schools.name vs students.name. We do NOT
        clarify when a table is explicitly named (that's a normal query) nor when
        multiple tables are named (that's a join).
        """
        q = working_q.lower()
        table_matches = [m for m in matches if m.type == "table"]
        named_table = any(
            re.search(r"\b" + re.escape((m.token or "").lower()) + r"\b", q)
            for m in table_matches if m.token
        )
        if named_table:
            return None

        col_matches = [m for m in matches if m.type == "column"]
        if not col_matches:
            return None
        top = max(m.score for m in col_matches)
        near = [m for m in col_matches if top - m.score <= 5.0 and m.score >= 90.0]
        tables_involved = {m.table for m in near}
        if len(tables_involved) < 2:
            return None

        from nql.query.ambiguity import ClarificationOption
        seen, options = set(), []
        for m in sorted(near, key=lambda x: -x.score):
            key = f"{m.table}.{m.column}"
            if key in seen:
                continue
            seen.add(key)
            options.append(ClarificationOption(
                id=key, label=key.replace("_", " ").title(),
                context=f"Match score: {m.score:.0f}"))
        return options

    @staticmethod
    def _is_off_topic(question: str) -> bool:
        q = question.lower()
        return any(re.search(p, q) for p in _OFF_TOPIC_PATTERNS)

    @staticmethod
    def _has_schema_grounding(question: str, matches, schema) -> bool:
        """Require explicit schema linkage — blocks spurious fuzzy-only matches."""
        q = question.lower()
        for t in schema.tables:
            for name in (t.name.lower(), t.name.rstrip("s").lower()):
                if re.search(r"\b" + re.escape(name) + r"\b", q):
                    return True
        strong = [m for m in matches if m.score >= 110.0 and m.type in ("table", "column")]
        if strong:
            return True
        # "what is X" with no schema anchor is almost always off-topic.
        if re.match(r"^what is (the )?\w+", q):
            return False
        # Pure value fuzzy hits (e.g. 'weather' -> album title) are not grounding.
        if matches and all(m.type == "value" or m.score < 100 for m in matches):
            return False
        return bool(matches)

    @staticmethod
    def _token_coverage(question: str, plan, strong_words=None) -> float:
        """Fraction of meaningful query tokens that were resolved into the plan
        (columns/filters/tables) or covered by a strong match. Drives honest
        confidence: unmatched tokens lower the score instead of inflating it."""
        stop = {"show", "list", "get", "all", "the", "a", "an", "of", "for", "to",
                "me", "please", "give", "with", "and", "or", "in", "on", "by",
                "from", "where", "only", "just", "display", "count", "how", "many",
                "what", "is", "are", "like", "today", "that", "which", "who"}
        tokens = [t for t in re.findall(r"\b\w+\b", question.lower()) if t not in stop and len(t) > 1]
        if not tokens:
            return 1.0
        resolved = set(strong_words or set())
        for t in plan.tables:
            resolved.update(re.findall(r"\b\w+\b", t.lower()))
        for sc in plan.select_columns:
            if sc.get("column") and sc["column"] != "*":
                resolved.update(re.findall(r"\b\w+\b", sc["column"].lower()))
        for f in plan.filters:
            resolved.update(re.findall(r"\b\w+\b", str(f.value).lower()))
            resolved.update(re.findall(r"\b\w+\b", f.column.lower()))
        hit = 0
        for t in tokens:
            if t in resolved or t.rstrip("s") in resolved or any(t in r or r in t for r in resolved):
                hit += 1
        return hit / len(tokens)

    def schema_report(self, schema: Optional[str] = None) -> Dict[str, Any]:
        """Generates a health report of the database schema."""
        # RC2 SaaS Refactor: Determine which schema instance to report on
        target_schema = schema or self.config.public_schema or "default"
        self._init_schema(target_schema)
        
        inst_key = target_schema if target_schema in self._schema_instances else "default"
        if inst_key not in self._schema_instances:
            # Fallback to the first available instance if any
            if self._schema_instances:
                inst_key = list(self._schema_instances.keys())[0]
            else:
                return {"status": "Empty", "error": "No schema indexed."}

        s = self._schema_instances[inst_key]["schema"]
        tables = [{"name": t.name, "columns": [{"name": c.name, "type": c.type, "primary_key": c.primary_key} for c in t.columns]} for t in s.tables]
        col_count = sum(len(t.columns) for t in s.tables)
        fk_count = sum(1 for t in s.tables for c in t.columns if c.foreign_key)
        alias_count = sum(len(t.aliases) for t in s.tables) + sum(len(c.aliases) for t in s.tables for c in t.columns)
        
        return {
            "schema_name": s.schema_name, 
            "tables": tables, 
            "table_count": len(tables), 
            "columns": col_count, 
            "foreign_keys": fk_count, 
            "aliases": alias_count, 
            "hash": s.hash, 
            "status": "Healthy" if len(tables) > 0 else "Empty"
        }

    def chat(self, question: str, **kwargs) -> ChatResponse:
        return self.ask(question, **kwargs)
