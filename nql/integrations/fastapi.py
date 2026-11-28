from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: Optional[str] = Field(default=None, max_length=128)
    execute: bool = True
    explain: bool = False
    tenant_id: Optional[str] = Field(default=None, max_length=128)
    debug: bool = False


def _public_tenant() -> Optional[str]:
    return None


class FastAPIChatRouter:
    def __init__(self, bot_instance, tenant_dependency: Optional[Callable] = None):
        self.bot = bot_instance
        self.tenant_dependency = tenant_dependency or _public_tenant
        self.router = APIRouter(prefix="/nql", tags=["NQL"])
        self._setup_routes()

    def _setup_routes(self):
        def check_tenant(request: ChatRequest, tenant_id: Optional[str]) -> None:
            if request.tenant_id is not None and request.tenant_id != tenant_id:
                raise HTTPException(403, "The requested tenant is unavailable.")

        @self.router.post("/chat")
        def chat(request: ChatRequest, tenant_id: Optional[str] = Depends(self.tenant_dependency)):
            check_tenant(request, tenant_id)
            return self.bot.ask(
                question=request.question,
                session_id=request.session_id,
                execute=request.execute,
                explain=request.explain,
                tenant_id=tenant_id,
                debug=request.debug,
            ).model_dump()

        @self.router.post("/sql")
        def get_sql(request: ChatRequest, tenant_id: Optional[str] = Depends(self.tenant_dependency)):
            check_tenant(request, tenant_id)
            response = self.bot.ask(
                question=request.question,
                session_id=request.session_id,
                execute=False,
                explain=request.explain,
                tenant_id=tenant_id,
            )
            return {"sql": response.sql, "error": response.error, "clarification": response.clarification}

        @self.router.get("/schema")
        def schema_report(
            schema_name: Optional[str] = None, tenant_id: Optional[str] = Depends(self.tenant_dependency)
        ):
            try:
                schema = self.bot.resolve_schema(tenant_id)
            except ValueError:
                raise HTTPException(403, "The requested tenant is unavailable.") from None
            if schema_name is not None and schema_name != schema:
                raise HTTPException(403, "The requested database schema is unavailable.")
            try:
                return self.bot.schema_report(schema=schema)
            except SQLAlchemyError:
                raise HTTPException(503, "The data source is unavailable.") from None

        @self.router.get("/health")
        def health():
            return {"status": "healthy", "version": "3.0.0",
                    "backend": getattr(self.bot, "active_backend", "unknown")}

        @self.router.get("/report")
        def full_report(tenant_id: Optional[str] = Depends(self.tenant_dependency)):
            report = schema_report(tenant_id=tenant_id)
            return {"schema": report, "backend": getattr(self.bot, "active_backend", "unknown")}


def get_nql_router(bot_instance, tenant_dependency: Optional[Callable] = None) -> APIRouter:
    return FastAPIChatRouter(bot_instance, tenant_dependency=tenant_dependency).router
