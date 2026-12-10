"""Phase 1 tests — POST /analyse API."""

import io
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_analyse_text_phishing():
    r = client.post("/analyse", json={"text": "Pay now, send your password urgently, your account will be closed."})
    assert r.status_code == 200
    body = r.json()
    assert body["content_type"] == "text"
    assert body["status"] == "ok"
    codes = {i["code"] for i in body["indicators"]}
    assert "urgent_payment" in codes
    assert "credential_request" in codes


def test_analyse_text_empty_is_400():
    assert client.post("/analyse", json={"text": ""}).status_code == 400


def test_analyse_file_txt():
    r = client.post(
        "/analyse/file",
        files={"file": ("note.txt", io.BytesIO(b"Hello, meet tomorrow."), "text/plain")},
    )
    assert r.status_code == 200
    assert r.json()["content_type"] == "text"


def test_analyse_file_unsupported_is_400():
    r = client.post(
        "/analyse/file",
        files={"file": ("evil.bin", io.BytesIO(b"\x00\x01\x02\x03"), "application/octet-stream")},
    )
    assert r.status_code == 400
