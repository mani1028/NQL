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
        self.embeddings = SemanticEmbeddings()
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
        matcher = SemanticMatcher(schema, data_profile=profile_data)
        
        # Build embeddings index for semantic search
        self.embeddings.index_schema(matcher.elements)

        planner = MLPlanner(graph)
        planner.embeddings_engine = self.embeddings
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
        else:
            inst = public_inst

        # Standard pipeline...
        ctx = self.memory.get_context(session_id)
        

        rewritten_question = QueryRewriter.rewrite(question, ctx)
        working_q, output_mode = CommandParser.parse(rewritten_question)
        
        matches = inst["matcher"].match(working_q)
        
        # RC2-V2: Cross-Schema Search fallback
        # If tenant search yields nothing, try public schema (might be a management question)
        if not matches and inst != public_inst:
            matches = public_inst["matcher"].match(working_q)
            if matches: inst = public_inst # Switch to public instance if match found there

        
        # Phase C: Ambiguity Checking
        if matches:
            candidates = [(f"{m.table}.{m.column}" if m.type == "column" else m.table, m.score) for m in matches]
            clarification_options = self.clarifier.check_ambiguity(candidates)
            if clarification_options:
                return ChatResponse(
                    sql="", rows=[], confidence=0.0, columns=[], 
                    error=None, session_id=session_id,
                    clarification=self.clarifier.generate_clarification_response(working_q, clarification_options)
                )

        if not matches and not ctx.last_table:
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[], error="No relevant entities found.", session_id=session_id)
        
        plan = inst["planner"].create_plan(matches, working_q)
        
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

        # Confidence Calculation
        matcher_score = max([m.score for m in matches]) if matches else 0.0
        ml_meta = getattr(plan, 'ml_metadata', {}) or {}
        planner_conf = ml_meta.get('planner_confidence', 0.5)
        join_conf = ml_meta.get('join_confidence', 1.0)
        confidence = ConfidenceEngine.calculate(matcher_score, planner_conf, join_conf)

        # Execution
        rows, columns = [], []
        if execute: 
            try:
                rows, columns = self.executor.execute(sql)
            except Exception as e:
                return ChatResponse(sql=sql, rows=[], confidence=0.0, columns=[], error=f"Execution error: {str(e)}", session_id=session_id)
        
        exp_text = self.explainer.explain(plan) if explain or self.config.enable_explain else None
        formatted_answer = ResponseFormatter.format(question=working_q, rows=rows, columns=columns, plan=plan, mode=output_mode)
        
        return ChatResponse(
            sql=sql, rows=rows, confidence=confidence, columns=columns, 
            explanation=exp_text, session_id=session_id, 
            formatted_answer=formatted_answer, output_mode=output_mode,
            confidence_details={"matcher": matcher_score, "planner": planner_conf, "join": join_conf},
            matched_terms=matches if debug else [],
            ml_metadata=ml_meta if debug else None
        )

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
