"""Phase 0 tests — health endpoint only.

These tests use a temporary SQLite database so they run without
Docker or PostgreSQL.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_service_info():
    r = client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == "whatsapp-guardian-ai"
    assert body["health"] == "/health"


def test_health_returns_ok_and_database_field():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["service"] == "whatsapp-guardian-ai"
    assert body["database"] in ("ok", "unavailable")
