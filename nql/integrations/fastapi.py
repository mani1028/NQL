from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, List

class ChatRequest(BaseModel):
    question: str
    session_id: Optional[str] = None
    execute: bool = True
    explain: bool = False
    tenant_id: Optional[str] = None
    debug: bool = False

class FastAPIChatRouter:
    def __init__(self, bot_instance):
        self.bot = bot_instance
        self.router = APIRouter(prefix="/nql", tags=["NQL"])
        self._setup_routes()

    def _setup_routes(self):
        @self.router.post("/chat")
        async def chat(request: ChatRequest):
            try:
                response = self.bot.ask(
                    question=request.question,
                    session_id=request.session_id,
                    execute=request.execute,
                    explain=request.explain,
                    tenant_id=request.tenant_id,
                    debug=request.debug
                )
                return response.model_dump()
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @self.router.post("/sql")
        async def get_sql(request: ChatRequest):
            # Export mode
            try:
                response = self.bot.ask(
                    question=request.question,
                    session_id=request.session_id,
                    execute=False,
                    explain=request.explain,
                    tenant_id=request.tenant_id
                )
                return {"sql": response.sql}
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @self.router.get("/schema")
        async def schema_report(schema_name: Optional[str] = None):
            try:
                return self.bot.schema_report(schema=schema_name)
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @self.router.get("/health")
        async def health():
            return {"status": "healthy", "version": "3.0.0",
                    "backend": getattr(self.bot, "active_backend", "unknown")}

        @self.router.get("/report")
        async def full_report():
            # Diagnostic report
            return {
                "bot_config": self.bot.config.model_dump(),
                "schemas": list(self.bot._schema_instances.keys())
            }

def get_nql_router(bot_instance) -> APIRouter:
    return FastAPIChatRouter(bot_instance).router
