"""Serve sample databases and administrator-configured read-only data sources."""
from __future__ import annotations

import importlib
import json
import logging
import os
import sys
from pathlib import Path
from secrets import compare_digest
from tempfile import TemporaryDirectory
from threading import RLock
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from nql import Config, NQL

app = FastAPI(title="NQL API", version="3.0.0")
logger = logging.getLogger(__name__)

origins = os.getenv("NQL_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

DEMOS = {
    "school": "School ERP (demo)",
    "chinook": "Chinook Music Store",
    "ecommerce": "E-commerce",
    "crm": "CRM",
    "hospital": "Hospital",
}
DATA_DIR = Path(os.getenv("NQL_DATA_DIR", str(ROOT / "data")))
engines: Dict[str, NQL] = {}
engine_lock = RLock()
bearer = HTTPBearer(auto_error=False)


def _require_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
) -> None:
    key = os.getenv("NQL_API_KEY")
    if key and (
        not credentials or not compare_digest(credentials.credentials.encode(), key.encode())
    ):
        raise HTTPException(401, "A valid NQL API key is required.")


def _source_url(source: str) -> str:
    if source.startswith("demo:"):
        name = source.split(":", 1)[1]
        if name in DEMOS:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            builder = importlib.import_module(f"evaluation.datasets.{name}.build")
            path = DATA_DIR / f"demo_{name}.db"
            # Publish a complete database to readers, including concurrent server workers.
            with TemporaryDirectory(dir=DATA_DIR) as work:
                temporary_path = Path(work) / path.name
                builder.build(temporary_path)
                temporary_path.replace(path)
            return f"sqlite:///{path.resolve()}"
    elif os.getenv("NQL_API_KEY"):
        sources = json.loads(os.getenv("NQL_DATA_SOURCES", "{}"))
        if source in sources:
            return sources[source]
    raise HTTPException(404, "Unknown NQL data source.")


def _get_engine(source: str) -> NQL:
    with engine_lock:
        if source not in engines:
            url = _source_url(source)
            engines[source] = NQL(url, config=Config(semantic_backend="lexical", enable_cache=False))
        return engines[source]


def _engine_error() -> HTTPException:
    logger.error("NQL could not complete a data source request.")
    return HTTPException(503, "The data source is unavailable.")


class ConnectRequest(BaseModel):
    connection_url: str = Field(min_length=1, max_length=128)


class PlanRequest(ConnectRequest):
    question: str = Field(min_length=1, max_length=4000)


class AskRequest(PlanRequest):
    session_id: Optional[str] = Field(default=None, max_length=128)
    explain: bool = True
    execute: bool = True


class FeedbackRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    predicted_plan: Dict[str, Any]
    user_correction: Optional[Dict[str, Any]] = None
    rating: int = Field(ge=0, le=1)


@app.get("/health")
def health():
    return {"status": "ok", "version": "3.0.0", "engine": "NQL"}


@app.get("/demos")
def list_demos():
    return {"demos": [{"id": name, "label": label, "url": f"demo:{name}"} for name, label in DEMOS.items()]}


@app.post("/connect", dependencies=[Depends(_require_api_key)])
def connect(req: ConnectRequest):
    try:
        source = req.connection_url.strip()
        engine = _get_engine(source)
        return {
            "status": "connected",
            "connection_url": source,
            "schema": engine.schema_report(),
            "backend": engine.active_backend,
        }
    except HTTPException:
        raise
    except Exception:
        raise _engine_error() from None


@app.post("/ask", dependencies=[Depends(_require_api_key)])
def ask(req: AskRequest):
    try:
        return _get_engine(req.connection_url.strip()).ask(
            req.question, session_id=req.session_id, execute=req.execute, explain=req.explain
        ).model_dump()
    except HTTPException:
        raise
    except Exception:
        raise _engine_error() from None


@app.post("/plan", dependencies=[Depends(_require_api_key)])
def plan(req: PlanRequest):
    try:
        response = _get_engine(req.connection_url.strip()).ask(
            req.question, execute=False, explain=True, debug=True
        )
        return {"plan": response.plan_trace or {}, "error": response.error, "clarification": response.clarification}
    except HTTPException:
        raise
    except Exception:
        raise _engine_error() from None


@app.post("/feedback", dependencies=[Depends(_require_api_key)])
def feedback(req: FeedbackRequest):
    from nql.enterprise.learning import FeedbackManager

    if not os.getenv("NQL_API_KEY"):
        raise HTTPException(403, "Feedback requires an authenticated deployment.")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manager = FeedbackManager(str(DATA_DIR / "feedback_inbox.jsonl"))
    manager.record_feedback(req.question, req.predicted_plan, req.user_correction, req.rating)
    return {"status": "recorded"}


@app.post("/disconnect", dependencies=[Depends(_require_api_key)])
def disconnect(req: ConnectRequest):
    with engine_lock:
        engine = engines.pop(req.connection_url.strip(), None)
        if engine:
            engine.close()
    return {"status": "disconnected"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8900)
