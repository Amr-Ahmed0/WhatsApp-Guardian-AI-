"""WhatsApp Guardian AI — FastAPI backend, Phase 1.

Phase 1 adds the multimodal analysis engine (POST /analyse).
No ML classification, risk score, or LLM explanation yet — Phase 2.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from .analysis_api import router as analysis_router
from .config import settings
from .dashboard_api import router as dashboard_router
from .database import engine, init_db
from .ingest_api import router as ingest_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.include_router(analysis_router)
app.include_router(ingest_router)
app.include_router(dashboard_router)


@app.get("/")
def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "phase": "4 — alerts and dashboard",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health():
    """Health check: app is up, and database connectivity is reported
    honestly — "ok" or "unavailable", never faked."""
    db_status = "unavailable"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        db_status = "unavailable"
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "database": db_status,
    }
