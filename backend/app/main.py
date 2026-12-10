"""WhatsApp Guardian AI — FastAPI backend, Phase 0.

Phase 0 exposes only the foundation: a root info endpoint and a
health-check endpoint. No analysis, classification, or verdict exists
yet — those arrive in Phases 1-2.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from .config import settings
from .database import engine, init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)


@app.get("/")
def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "phase": "0 — foundation only",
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
