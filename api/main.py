"""NQL HTTP API for the React frontend and integrations."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from nql import NQL, Config

app = FastAPI(title="NQL API", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engines: Dict[str, NQL] = {}
_resolved_urls: Dict[str, str] = {}

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)


def _resolve_connection_url(connection_url: str) -> str:
    """Resolve friendly demo URLs to real SQLite paths."""
    url = connection_url.strip()
    if url in _resolved_urls:
        return _resolved_urls[url]

    if url.startswith("demo:"):
        name = url.split(":", 1)[1].lower()
        builders = {
            "school": "evaluation.datasets.school.build",
            "chinook": "evaluation.datasets.chinook.build",
            "ecommerce": "evaluation.datasets.ecommerce.build",
            "crm": "evaluation.datasets.crm.build",
            "hospital": "evaluation.datasets.hospital.build",
        }
        if name not in builders:
            raise ValueError(
                f"Unknown demo database '{name}'. "
                f"Try: {', '.join(f'demo:{k}' for k in builders)}"
            )
        import importlib
        mod = importlib.import_module(builders[name])
        db_path = DATA_DIR / f"demo_{name}.db"
        resolved = mod.build(db_path)
        _resolved_urls[url] = resolved
        return resolved

    # Relative sqlite path: sqlite://./data/my.db
    if url.startswith("sqlite:///./") or url.startswith("sqlite://./"):
        rel = url.split("sqlite://", 1)[1].lstrip("/")
        abs_path = (ROOT / rel).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        resolved = f"sqlite:///{abs_path}"
        _resolved_urls[url] = resolved
        return resolved

    _resolved_urls[url] = url
    return url


def _get_engine(connection_url: str) -> NQL:
    resolved = _resolve_connection_url(connection_url)
    if resolved not in engines:
        cfg = Config(semantic_backend="lexical", enable_cache=True)
        engines[resolved] = NQL(resolved, config=cfg)
    return engines[resolved]


class ConnectRequest(BaseModel):
    connection_url: str


class AskRequest(BaseModel):
    connection_url: str
    question: str
    session_id: Optional[str] = None
    explain: bool = True
    execute: bool = True


class PlanRequest(BaseModel):
    connection_url: str
    question: str


class FeedbackRequest(BaseModel):
    question: str
    predicted_plan: Dict[str, Any]
    user_correction: Optional[Dict[str, Any]] = None
    rating: int = Field(ge=0, le=1)


@app.get("/health")
async def health():
    return {"status": "ok", "version": "3.0.0", "engine": "NQL"}


@app.get("/demos")
async def list_demos():
    return {
        "demos": [
            {"id": "school", "label": "School ERP (demo)", "url": "demo:school"},
            {"id": "chinook", "label": "Chinook Music Store", "url": "demo:chinook"},
            {"id": "ecommerce", "label": "E-commerce", "url": "demo:ecommerce"},
            {"id": "crm", "label": "CRM", "url": "demo:crm"},
            {"id": "hospital", "label": "Hospital", "url": "demo:hospital"},
        ]
    }


@app.post("/connect")
async def connect(req: ConnectRequest):
    try:
        resolved = _resolve_connection_url(req.connection_url)
        engine = _get_engine(req.connection_url)
        report = engine.schema_report()
        return {
            "status": "connected",
            "connection_url": req.connection_url,
            "resolved_url": resolved,
            "schema": report,
            "backend": engine.active_backend,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/ask")
async def ask(req: AskRequest):
    try:
        engine = _get_engine(req.connection_url)
        response = engine.ask(
            req.question,
            session_id=req.session_id,
            execute=req.execute,
            explain=req.explain,
        )
        return response.model_dump()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/plan")
async def plan(req: PlanRequest):
    try:
        engine = _get_engine(req.connection_url)
        trace = engine.plan(req.question)
        return {"plan": trace}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/feedback")
async def feedback(req: FeedbackRequest):
    from nql.enterprise.learning import FeedbackManager
    fm = FeedbackManager()
    fm.record_feedback(req.question, req.predicted_plan, req.user_correction, req.rating)
    return {"status": "recorded"}


@app.post("/disconnect")
async def disconnect(req: ConnectRequest):
    resolved = _resolved_urls.pop(req.connection_url, None)
    if resolved and resolved in engines:
        del engines[resolved]
    return {"status": "disconnected"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8900)
