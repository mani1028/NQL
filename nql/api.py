"""Public, plug-and-play entry point for NQL.

    from nql import NQL

    db = NQL("sqlite:///app.db")     # auto-detects the best installed backend
    db.ask("show schools")
    db.ask("director names")
    db.ask("count schools")

``NQL`` is a thin, database-agnostic facade over the engine. It adds:
  * auto semantic-backend selection (offline-safe),
  * stateful chat commands (``/schema``, ``/history``, ``/reset``, ``/help``),
  * convenience helpers (:meth:`table`, :meth:`json`, :meth:`csv`, :meth:`markdown`).
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from .engine import ERPBot
from .config import Config
from sqlalchemy.exc import SQLAlchemyError

from .models import ChatResponse, SessionContext
from .semantic import available_backends


class NQL(ERPBot):
    def __init__(
        self,
        connection_url: str,
        config: Optional[Config] = None,
        backend: Optional[str] = None,
        **overrides: Any,
    ) -> None:
        cfg = config.model_copy() if config else Config()
        if backend:
            cfg.semantic_backend = backend
        for key, value in overrides.items():
            if hasattr(cfg, key):
                setattr(cfg, key, value)
        super().__init__(connection_url, cfg)

    # -- stateful chat commands -------------------------------------------
    def ask(self, question: str, session_id: Optional[str] = None, **kwargs) -> ChatResponse:
        cmd = (question or "").strip().lower()

        commands = {"/schema", "/tables", "/history", "/reset", "/clear"}
        if cmd in commands:
            tenant_id = kwargs.get("tenant_id")
            try:
                schema = self.resolve_schema(tenant_id)
            except ValueError as exc:
                return ChatResponse(sql="", rows=[], confidence=0.0, columns=[], error=str(exc), session_id=session_id)
            sid = session_id or "default"
            memory_key = self.memory_key(sid, tenant_id, schema)

        if cmd in ("/schema", "/tables"):
            try:
                report = self.schema_report(schema)
            except SQLAlchemyError:
                return ChatResponse(sql="", rows=[], confidence=0.0, columns=[],
                                    error="The requested database schema is unavailable.", session_id=session_id)
            lines = [f"Schema: {report.get('schema_name')} "
                     f"({report.get('table_count')} tables, {report.get('columns')} columns)"]
            for t in report.get("tables", []):
                cols = ", ".join(c["name"] for c in t["columns"])
                lines.append(f"  • {t['name']}: {cols}")
            return ChatResponse(sql="", rows=report.get("tables", []), confidence=1.0,
                                columns=["name", "columns"], session_id=session_id,
                                formatted_answer="\n".join(lines))

        if cmd in ("/history",):
            ctx = self.memory.get_context(memory_key) if self.config.enable_memory else SessionContext()
            history = [{"question": ctx.last_question, "sql": ctx.last_sql,
                        "table": ctx.last_table}]
            answer = (f"Last question: {ctx.last_question or '(none)'}\n"
                      f"Last SQL: {ctx.last_sql or '(none)'}")
            return ChatResponse(sql=ctx.last_sql or "", rows=history, confidence=1.0,
                                columns=["question", "sql", "table"], session_id=sid,
                                formatted_answer=answer)

        if cmd in ("/reset", "/clear"):
            self.memory.clear_session(memory_key)
            return ChatResponse(sql="", rows=[], confidence=1.0, columns=[],
                                session_id=sid, formatted_answer="Context cleared.")

        if cmd in ("/help",):
            return ChatResponse(sql="", rows=[], confidence=1.0, columns=[],
                                session_id=session_id, formatted_answer=self._help_text())

        return super().ask(question, session_id=session_id, **kwargs)

    # -- convenience formatters -------------------------------------------
    def table(self, question: str, **kw) -> str:
        return self.ask(f"/table {question}", **kw).formatted_answer or ""

    def json(self, question: str, **kw) -> str:
        return self.ask(f"/json {question}", **kw).formatted_answer or ""

    def csv(self, question: str, **kw) -> str:
        return self.ask(f"/csv {question}", **kw).formatted_answer or ""

    def markdown(self, question: str, **kw) -> str:
        return self.ask(f"/markdown {question}", **kw).formatted_answer or ""

    def sql(self, question: str, **kw) -> str:
        return self.ask(question, execute=False, **kw).sql

    def explain_plan(self, question: str, **kw) -> str:
        """Return structured planner reasoning for a question."""
        return self.ask(question, explain=True, execute=False, **kw).explanation or ""

    def plan(self, question: str, **kw) -> Dict[str, Any]:
        """Return structured plan trace as a dict (for programmatic use)."""
        r = self.ask(question, explain=True, execute=False, debug=True, **kw)
        return r.plan_trace or {}

    # -- diagnostics ------------------------------------------------------
    def backends(self) -> Dict[str, bool]:
        """Which semantic backends are installed/loadable right now."""
        return available_backends()

    @property
    def active_backend(self) -> str:
        return self.embeddings.backend_name

    @staticmethod
    def _help_text() -> str:
        return (
            "NQL commands:\n"
            "  /schema     show tables and columns\n"
            "  /history    show last question and SQL\n"
            "  /reset      clear conversation context\n"
            "  /table      render result as an ASCII table\n"
            "  /json       render result as JSON\n"
            "  /csv        render result as CSV\n"
            "  /markdown   render result as a Markdown table\n"
            "  /sql        show generated SQL only\n"
            "  /explain    explain how the query was interpreted\n"
        )
