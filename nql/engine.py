from .scanner import SchemaScanner
from .matcher import SemanticMatcher
from .graph import RelationshipGraph
from .rule_planner import RulePlanner
from .text_utils import singularize, word_forms
import difflib
from .builder import SQLBuilder
from .executor import QueryExecutor
from .models import ChatResponse, OutputMode, SessionContext
from .command_parser import CommandParser
from .response_formatter import ResponseFormatter
from .enterprise.memory import SessionManager, QueryRewriter
from .enterprise.explanation import QueryExplainer


from .confidence import ConfidenceEngine
from .validator import SQLValidator
from .schema_cache import SchemaCache
from .config import Config
from typing import Any, Dict, Optional
import uuid



import time
from threading import RLock
from sqlalchemy.exc import SQLAlchemyError
import re


from nql.plugins.plugin_manager import PluginManager
from nql.schema.embeddings import SemanticEmbeddings
from nql.schema.profiler import DatabaseProfiler

from nql.query.ambiguity import AmbiguityClarifier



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

        self.executor = QueryExecutor(
            connection_url, max_rows=self.config.max_rows_per_query, timeout=self.config.query_timeout
        )
        self.scanner = SchemaScanner(connection_url, engine=self.executor.engine)
        self.cache = (
            SchemaCache(self.config.cache_dir, namespace=self.executor.engine.url.render_as_string())
            if self.config.enable_cache else None
        )
        self.builder = SQLBuilder(self.executor.engine.dialect)
        self._schema_lock = RLock()
        dialect = self.executor.engine.dialect.name
        if dialect not in {"sqlite", "postgresql", "mysql", "mariadb"}:
            self.executor.engine.dispose()
            raise ValueError(f"Unsupported database dialect: {dialect}.")
        if self.config.public_schema:
            self.default_schema = self.scanner._get_dialect_schema(self.config.public_schema)
        else:
            self.default_schema = self.executor.engine.url.database if dialect in {"mysql", "mariadb"} else (
                "public" if dialect == "postgresql" else None
            )
        self.memory = SessionManager(
            max_history=self.config.max_session_history, max_sessions=self.config.max_sessions
        )
        self.explainer = QueryExplainer()
        
        self.profiler = DatabaseProfiler(self.executor, self.builder)
        self.embeddings = SemanticEmbeddings(backend=self.config.semantic_backend)

        self.clarifier = AmbiguityClarifier()
        self._schema_instances: Dict[str, Dict[str, Any]] = {}
        
        # 1. Load Public Schema (Management/Global data)
        self._init_schema(self.default_schema)
        
    def register_plugin(self, plugin):
        with self._schema_lock:
            self.plugin_manager.register(plugin)
            self._schema_instances.clear()
            self.embeddings = SemanticEmbeddings(backend=self.config.semantic_backend)
            self._init_schema(self.default_schema)

    def bootstrap_all_schemas(self):
        """Deprecated in favor of Template Architecture. Use tenant_template_schema instead."""
        pass

    def _init_schema(self, schema_name: Optional[str]):
        with self._schema_lock:
            key = schema_name or "default"
            if key in self._schema_instances:
                return self._schema_instances[key]
            version = f"{self.config.model_version}:{self.config.plugin_version}"
            schema = None
            if self.cache:
                current_hash = f"{version}:{self.scanner.get_schema_hash(schema_name)}"
                schema = self.cache.load(key, current_hash)
            if schema is None:
                schema = self.scanner.scan(schema_name)
                if self.cache:
                    schema.hash = current_hash
                    self.cache.save(schema)
            profile_data = self.profiler.profile(schema, schema_name) if self.config.enable_profiler else {}
            graph = RelationshipGraph(schema)
            matcher = SemanticMatcher(
                schema, data_profile=profile_data, synonyms=self.plugin_manager.get_all_synonyms()
            )
            embeddings = self.embeddings
            if key != (self.default_schema or "default"):
                embeddings = SemanticEmbeddings(backend=self.config.semantic_backend)
            if self.config.enable_embeddings:
                embeddings.index_schema(matcher.elements)

            planner = RulePlanner(graph)
            if self.config.enable_embeddings:
                planner.embeddings_engine = embeddings
            planner.data_profile = profile_data
            instance = {
                "schema": schema, "graph": graph, "matcher": matcher,
                "planner": planner, "validator": SQLValidator(schema),
            }
            self._schema_instances[key] = instance
            return instance

    def resolve_schema(self, tenant_id: Optional[str]) -> Optional[str]:
        if tenant_id is None:
            return self.default_schema
        resolve = self.config.schema_resolver
        try:
            schema = resolve(tenant_id) if resolve and tenant_id else None
        except LookupError:
            schema = None
        if not isinstance(schema, str) or not schema or schema in {self.default_schema, self.config.tenant_template_schema}:
            raise ValueError("No database schema is assigned to this tenant.")
        if self.executor.engine.dialect.name == "sqlite" and schema in {"main", "temp", "public"}:
            raise ValueError("No database schema is assigned to this tenant.")
        return schema

    @staticmethod
    def memory_key(session_id, tenant_id, schema):
        return (tenant_id, schema, session_id)

    def close(self):
        self.executor.engine.dispose()

    def ask(self, question: str, session_id: Optional[str] = None, tenant_id: Optional[str] = None, execute: bool = True, explain: bool = False, debug: bool = False) -> ChatResponse:
        start_perf = time.perf_counter()
        persistent_session = session_id is not None and self.config.enable_memory
        session_id = session_id or str(uuid.uuid4())
        
        
        try:
            schema_name = self.resolve_schema(tenant_id)
            inst = self._init_schema(schema_name)
        except (ValueError, SQLAlchemyError):
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                error="The requested database schema is unavailable.",
                                session_id=session_id)

        memory_key = self.memory_key(session_id, tenant_id, schema_name)
        ctx = self.memory.get_context(memory_key) if persistent_session else SessionContext()

        normalizer = self.config.question_normalizer
        if normalizer:
            try:
                question = normalizer(question)
                if not isinstance(question, str) or not question.strip():
                    raise ValueError("The normalizer must return a non-empty question.")
            except Exception:
                return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                    error="The question could not be normalized.", session_id=session_id)
        question, output_mode = CommandParser.parse(question.strip())
        execute = execute and output_mode != OutputMode.SQL
        working_q = QueryRewriter.rewrite(question, ctx)

        if self._is_off_topic(working_q):
            return ChatResponse(
                sql="", rows=[], confidence=0.0, columns=[],
                error="I couldn't relate your question to the connected database.",
                session_id=session_id,
            )
        
        matches = inst["matcher"].match(working_q)
        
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
            hint = self._build_suggestion_hint(working_q, inst["schema"])
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[], error=f"No relevant entities found.{hint}", session_id=session_id)

        if not ctx.last_table and not self._has_schema_grounding(working_q, matches, inst["schema"]):
            hint = self._build_suggestion_hint(working_q, inst["schema"])
            return ChatResponse(
                sql="", rows=[], confidence=0.0, columns=[],
                error=f"I couldn't relate your question to the connected database.{hint}",
                session_id=session_id,
            )
        
        plan = inst["planner"].create_plan(matches, working_q)
        if plan.planning_error:
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                error=plan.planning_error, session_id=session_id)

        # Multi-turn: inherit prior tables/joins/filters/sort for follow-ups.
        if persistent_session and QueryRewriter.is_followup(question, ctx):
            plan = self.memory.merge_context(memory_key, plan, context=ctx)

        plan.limit = min(
            max(0, plan.limit) if plan.limit is not None else self.config.default_limit,
            self.config.max_limit,
            self.config.max_rows_per_query,
        )
        validation_errors = inst["validator"].validate_plan(plan)
        if validation_errors:
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                error=f"Query plan validation failed: {' '.join(validation_errors)}",
                                session_id=session_id)
        try:
            statement = self.builder.compile(plan, schema_name)
            sql = self.builder.display(statement)
        except (ValueError, SQLAlchemyError):
            return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                error="The selected tables and columns could not form a valid query.",
                                session_id=session_id)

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
                rows, columns = self.executor.execute(statement)
            except (SQLAlchemyError, ValueError):
                return ChatResponse(sql=sql, rows=[], confidence=0.0, columns=[],
                                    error="Execution failed. Check the connection, schema, and query timeout.",
                                    session_id=session_id)

        # Persist context for follow-up questions.
        if self.config.enable_memory and execute:
            try:
                plan.generated_sql = sql
                self.memory.update_context(memory_key, plan, working_q)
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
            for name in word_forms(t.name):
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
    def _build_suggestion_hint(question: str, schema) -> str:
        """Return a concise Did-you-mean / available-tables hint for refused queries."""
        table_names = [t.name for t in schema.tables]
        if not table_names:
            return ""
        vocab = list(dict.fromkeys(
            table_names + [c.name for t in schema.tables for c in t.columns]
        ))
        stop = {"show", "list", "get", "all", "the", "for", "with", "from", "where", "count", "how", "many", "what"}
        words = [w for w in re.findall(r"\b[a-zA-Z_]{3,}\b", question.lower()) if w not in stop]
        suggestions = []
        for w in words:
            for match in difflib.get_close_matches(w, vocab, n=2, cutoff=0.65):
                if match not in suggestions:
                    suggestions.append(match)
        parts = []
        if suggestions:
            parts.append(f"Did you mean: {', '.join(suggestions[:3])}?")
        sample_tables = ", ".join(table_names[:5])
        parts.append(f"Available tables: {sample_tables}.")
        parts.append(
            f"Try patterns like 'show {table_names[0]}', "
            f"'count {table_names[0]} per <group>', or '{table_names[0]} with <column> > <value>'."
        )
        return " " + " ".join(parts)

    @staticmethod
    def _token_coverage(question: str, plan, strong_words=None) -> float:
        """Fraction of meaningful query tokens that were resolved into the plan
        (columns/filters/tables) or covered by a strong match. Drives honest
        confidence: unmatched tokens lower the score instead of inflating it."""
        stop = {"show", "list", "get", "all", "the", "a", "an", "of", "for", "to",
                "me", "please", "give", "with", "and", "or", "not", "no", "except",
                "in", "on", "by", "per", "each", "group", "grouped", "having",
                "from", "where", "only", "just", "display", "count", "how", "many",
                "what", "is", "are", "like", "today", "that", "which", "who",
                "over", "under", "above", "below", "more", "less", "than", "at", "least", "most"}
        tokens = [t for t in re.findall(r"\b\w+\b", question.lower()) if t not in stop and len(t) > 1]
        if not tokens:
            return 1.0
        resolved = set(strong_words or set())
        for t in plan.tables:
            resolved.update(re.findall(r"\b\w+\b", t.lower()))
            resolved.add(singularize(t))
        for sc in plan.select_columns:
            if sc.get("column") and sc["column"] != "*":
                resolved.update(re.findall(r"\b\w+\b", sc["column"].lower()))
                resolved.add(singularize(sc["column"]))
        for f in plan.filters:
            resolved.update(re.findall(r"\b\w+\b", str(f.value).lower()))
            resolved.update(re.findall(r"\b\w+\b", f.column.lower()))
        for g in (getattr(plan, "filter_groups", None) or []):
            for f in g.conditions:
                resolved.update(re.findall(r"\b\w+\b", str(f.value).lower()))
                resolved.update(re.findall(r"\b\w+\b", f.column.lower()))
        for grp in (getattr(plan, "group_by", None) or []):
            resolved.update(re.findall(r"\b\w+\b", grp.get("column", "").lower()))
            resolved.update(re.findall(r"\b\w+\b", grp.get("table", "").lower()))
        for h in (getattr(plan, "having", None) or []):
            resolved.update(re.findall(r"\b\w+\b", str(h.value).lower()))
            resolved.update(re.findall(r"\b\w+\b", h.column.lower()))
        hit = 0
        for t in tokens:
            ts = singularize(t)
            if t in resolved or ts in resolved or any(t in r or r in t or ts in r for r in resolved):
                hit += 1
        return hit / len(tokens)

    def schema_report(self, schema: Optional[str] = None) -> Dict[str, Any]:
        """Generates a health report of the database schema."""
        target_schema = self.default_schema if schema is None else schema
        s = self._init_schema(target_schema)["schema"]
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
