"""Phase 4 tests: Telegram alerts, stats, message list, dashboard,
and the Notify sub-workflow JSON.

Honesty is the point: an alert must never claim delivery it did not
achieve, and the dashboard must show only real database rows.
"""

import json
import os
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app import alerts as alerts_mod
from app.config import settings
from app.main import app

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

client = TestClient(app)

ROOT = Path(__file__).resolve().parents[2]
SUB_WF = json.loads((ROOT / "n8n/workflows/sub-notify.json").read_text())


def _ingest(client, mid, verdict, score, level, quarantined=False):
    r = client.post("/ingest", json={
        "message_id": mid, "sender": "+201000000001", "content_type": "text",
        "text": "x", "source": "simulator", "risk_score": score,
        "risk_level": level, "verdict": verdict,
        "quarantined": quarantined, "status": "ok"})
    assert r.status_code == 200, r.text
    assert r.json()["stored"] is True


# ---------------------------------------------------------------- alerts

def test_alert_without_token_is_log_only(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    r = client.post("/alerts", json={
        "message_id": "m1", "severity": "critical", "risk_score": 90,
        "risk_level": "Critical", "verdict": "malicious", "action": "quarantined"})
    assert r.status_code == 200
    body = r.json()
    assert body["delivered"] is False
    assert body["channel"] == "log"
    assert "telegram_bot_token" in (body["error"] or "")


def test_alert_without_chat_id_is_log_only(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "fake-token")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    r = client.post("/alerts", json={"message_id": "m1", "severity": "warning"})
    assert r.json()["delivered"] is False
    assert "telegram_chat_id" in (r.json()["error"] or "")


def test_alert_telegram_success(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "tok")
    monkeypatch.setattr(settings, "telegram_chat_id", "123")

    def fake_post(url, json, timeout, trust_env):
        assert url == "https://api.telegram.org/bottok/sendMessage"
        assert json["chat_id"] == "123"
        assert "CRITICAL" in json["text"]
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})

    monkeypatch.setattr(alerts_mod.httpx, "post", fake_post)
    out = alerts_mod.send_telegram_alert({
        "message_id": "m1", "severity": "critical", "risk_score": 90,
        "risk_level": "Critical", "verdict": "malicious", "action": "quarantined",
        "explanation": "phishing"})
    assert out == {"channel": "telegram", "delivered": True, "error": None,
                   "telegram_message_id": 7}


def test_alert_telegram_rejected(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "bad")
    monkeypatch.setattr(settings, "telegram_chat_id", "123")

    def fake_post(url, json, timeout, trust_env):
        return httpx.Response(403, json={"ok": False, "description": "Forbidden: bot was blocked"})

    monkeypatch.setattr(alerts_mod.httpx, "post", fake_post)
    out = alerts_mod.send_telegram_alert({"message_id": "m1"})
    assert out["delivered"] is False
    assert out["channel"] == "log"
    assert "blocked" in (out["error"] or "")


def test_alert_telegram_network_failure(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "tok")
    monkeypatch.setattr(settings, "telegram_chat_id", "123")

    def fake_post(url, json, timeout, trust_env):
        raise httpx.ConnectError("dns down", request=None)

    monkeypatch.setattr(alerts_mod.httpx, "post", fake_post)
    out = alerts_mod.send_telegram_alert({"message_id": "m1"})
    assert out["delivered"] is False
    assert "failed" in (out["error"] or "")


# ---------------------------------------------------------------- stats / list

def test_stats_counts_real_rows():
    # Tests share one test DB, so assert on deltas, not absolutes.
    before = client.get("/stats").json()
    _ingest(client, "p4-s1", "safe", 5, "Low")
    _ingest(client, "p4-s2", "suspicious", 46, "Suspicious")
    _ingest(client, "p4-m1", "malicious", 90, "Critical", quarantined=True)
    _ingest(client, "p4-m2", "malicious", 85, "Critical", quarantined=True)
    s = client.get("/stats").json()
    assert s["total_messages"] == before["total_messages"] + 4
    assert s["by_verdict"].get("malicious", 0) == before["by_verdict"].get("malicious", 0) + 2
    assert s["by_verdict"].get("safe", 0) == before["by_verdict"].get("safe", 0) + 1
    assert s["by_risk_level"].get("Critical", 0) == before["by_risk_level"].get("Critical", 0) + 2
    assert s["quarantined"] == before["quarantined"] + 2


def test_messages_list_newest_first_and_limit():
    for i in range(5):
        _ingest(client, f"p4-l{i}", "safe", 5, "Low")
    r = client.get("/messages?limit=2")
    msgs = r.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["message_id"] == "p4-l4"
    assert msgs[1]["message_id"] == "p4-l3"
    assert msgs[0]["analysis"]["verdict"] == "safe"
    r = client.get("/messages?limit=200")
    assert len(r.json()["messages"]) <= 100  # limit is capped at 100
    assert any(m["message_id"] == "p4-l0" for m in r.json()["messages"])


def test_alerts_count_in_stats(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    before = client.get("/stats").json()
    _ingest(client, "p4-am1", "malicious", 90, "Critical", quarantined=True)
    client.post("/alerts", json={"message_id": "p4-am1", "severity": "critical"})
    client.post("/alerts", json={"message_id": "p4-am1", "severity": "critical"})
    s = client.get("/stats").json()
    assert s["alerts_total"] == before["alerts_total"] + 2
    assert s["alerts_delivered"] == before["alerts_delivered"]
    assert s["alerts_log_only"] == before["alerts_log_only"] + 2


# ---------------------------------------------------------------- dashboard

def test_dashboard_shows_real_data():
    _ingest(client, "p4-dm1", "malicious", 90, "Critical", quarantined=True)
    _ingest(client, "p4-ds1", "safe", 5, "Low")
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "p4-dm1" in r.text and "p4-ds1" in r.text
    assert "malicious" in r.text
    assert "90" in r.text
    assert "no messages yet" not in r.text


def test_dashboard_has_no_script_tags():
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "<script" not in r.text
    assert "WhatsApp Guardian" in r.text


# ---------------------------------------------------------------- sub-workflow

def test_sub_workflow_calls_backend_alerts():
    nodes = {n["name"]: n for n in SUB_WF["nodes"]}
    assert set(nodes) == {"Execute Workflow Trigger", "Build Alert",
                          "Send Alert", "Record Result"}
    send = nodes["Send Alert"]
    assert send["type"] == "n8n-nodes-base.httpRequest"
    assert send["parameters"]["url"] == "= {{$env.BACKEND_URL}}/alerts"
    assert "message_id" in send["parameters"]["jsonBody"]
    assert "verdict" in send["parameters"]["jsonBody"]
    assert "telegram" not in json.dumps(SUB_WF).lower().replace(
        "telegram delivery", "")
    conns = SUB_WF["connections"]
    assert conns["Execute Workflow Trigger"]["main"][0][0]["node"] == "Build Alert"
    assert conns["Build Alert"]["main"][0][0]["node"] == "Send Alert"
    assert conns["Send Alert"]["main"][0][0]["node"] == "Record Result"


def test_sub_workflow_record_result_is_honest():
    code = next(n for n in SUB_WF["nodes"]
                if n["name"] == "Record Result")["parameters"]["jsCode"]
    assert "delivered === true" in code
    assert "backend /alerts call failed" in code
    build = next(n for n in SUB_WF["nodes"]
                 if n["name"] == "Build Alert")["parameters"]["jsCode"]
    assert "delivered" not in build  # the backend decides delivery
