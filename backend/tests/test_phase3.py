"""Phase 3 tests — ingest/dedup/quarantine + workflow JSON + routing."""

import json
import os
import sys
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from fastapi.testclient import TestClient

from app.main import app
from simulate_n8n import route

client = TestClient(app)

ROOT = Path(__file__).resolve().parents[2]
MAIN_WF = json.loads((ROOT / "n8n/workflows/whatsapp-guardian-main.json").read_text())
SUB_WF = json.loads((ROOT / "n8n/workflows/sub-notify.json").read_text())


def test_ingest_stores_and_dedup_get():
    mid = "phase3-test-1"
    assert client.get(f"/messages/{mid}").json()["exists"] is False
    r = client.post("/ingest", json={
        "message_id": mid, "sender": "tester", "text": "hello",
        "risk_score": 5, "risk_level": "Low", "verdict": "safe",
    })
    assert r.status_code == 200
    assert r.json()["stored"] is True
    assert r.json()["quarantined"] is False
    got = client.get(f"/messages/{mid}").json()
    assert got["exists"] is True
    assert got["analysis"]["verdict"] == "safe"
    assert got["analysis"]["risk_score"] == 5


def test_ingest_is_idempotent():
    mid = "phase3-test-2"
    payload = {"message_id": mid, "text": "hello", "risk_score": 90,
               "risk_level": "Critical", "verdict": "malicious"}
    assert client.post("/ingest", json=payload).json()["stored"] is True
    second = client.post("/ingest", json=payload).json()
    assert second["stored"] is False
    assert second["duplicate"] is True
    # Still exactly one analysis row for that message.
    assert client.get(f"/messages/{mid}").json()["analysis"]["verdict"] == "malicious"


def test_ingest_malicious_is_quarantined():
    r = client.post("/ingest", json={
        "message_id": "phase3-test-3", "text": "x",
        "risk_score": 90, "risk_level": "Critical", "verdict": "malicious",
    })
    assert r.json()["quarantined"] is True
    assert client.get("/messages/phase3-test-3").json()["analysis"]["quarantined"] is True


def test_route_table_never_sends_unknown_to_safe():
    assert route("safe") == ("allowed", 200)
    assert route("suspicious") == ("user_review_required", 202)
    assert route("malicious") == ("quarantined", 200)
    assert route("unknown") == ("manual_review", 202)
    assert route("anything-else") == ("manual_review", 202)


def test_workflow_json_is_valid_and_connected():
    for wf in (MAIN_WF, SUB_WF):
        names = [n["name"] for n in wf["nodes"]]
        assert len(names) == len(set(names)), "duplicate node names"
        for src, outs in wf["connections"].items():
            assert src in names, f"connection from unknown node {src}"
            for out in outs.get("main", []):
                for t in out:
                    assert t["node"] in names, f"{src} -> unknown {t['node']}"
    # Main workflow: webhook entry, dedup, analyse, 4-way switch.
    types = [n["type"] for n in MAIN_WF["nodes"]]
    assert "n8n-nodes-base.webhook" in types
    assert types.count("n8n-nodes-base.httpRequest") == 7
    webhook = next(n for n in MAIN_WF["nodes"] if n["type"].endswith("webhook"))
    assert webhook["parameters"]["path"] == "whatsapp-guardian"
    assert webhook["parameters"]["httpMethod"] == "POST"
    switch = next(n for n in MAIN_WF["nodes"] if n["type"].endswith("switch"))
    assert len(switch["parameters"]["rules"]["values"]) == 4
    assert len(MAIN_WF["connections"]["Route by Verdict"]["main"]) == 5  # 4 + fallback
    # The switch must compare the verdict with a full IF-shaped rule
    # per output (bare {"value": ...} rules silently match everything).
    assert switch["parameters"].get("mode") == "rules"
    for rule, verdict in zip(switch["parameters"]["rules"]["values"],
                             ("safe", "suspicious", "malicious", "unknown")):
        cond = rule["conditions"]["conditions"][0]
        assert "verdict" in cond["leftValue"], verdict
        assert cond["rightValue"] == verdict, verdict
        assert cond["operator"] == {"type": "string", "operation": "equals"}
    # Dedup returns a full HTTP response, so Identify Type must restore
    # the original fields from Validate Payload, not from its input.
    identify = next(n for n in MAIN_WF["nodes"] if n["name"] == "Identify Type")
    assert "$('Validate Payload')" in identify["parameters"]["jsCode"]
    # /analyse puts message_id/sender/source under metadata, not top-level.
    for name in ("Store Safe", "Store Suspicious", "Store Malicious", "Store Unknown"):
        body = next(n for n in MAIN_WF["nodes"] if n["name"] == name)["parameters"]["jsonBody"]
        assert "body.metadata.message_id" in body, name
        assert "body.metadata.sender" in body, name
    # Every backend call uses the BACKEND_URL env var, never a hardcoded host.
    for n in MAIN_WF["nodes"]:
        if n["type"].endswith("httpRequest"):
            assert "$env.BACKEND_URL" in n["parameters"]["url"], n["name"]
    # Execute Workflow v1.1 wants workflowId as a resource-locator
    # object, and the Notify trigger accepts all data, so the prepared
    # alert item passes through (no workflowInputs).
    for name in ("Warn User", "Alert Critical", "Manual Review"):
        node = next(n for n in MAIN_WF["nodes"] if n["name"] == name)
        wid = node["parameters"]["workflowId"]
        assert isinstance(wid, dict) and wid.get("__rl") is True, name
        assert wid.get("mode") == "id", name
        assert "workflowInputs" not in node["parameters"], name
    for name in ("Prepare Warning", "Prepare Alert", "Prepare Review"):
        assert name in [n["name"] for n in MAIN_WF["nodes"]], name
    # No fake external notification: no Telegram/WhatsApp node anywhere.
    all_types = " ".join(types + [n["type"] for n in SUB_WF["nodes"]])
    assert "telegram" not in all_types.lower()
    assert "whatsapp" not in all_types.lower()
    # Analyse node retries and routes failures onward, never to Safe.
    analyse = next(n for n in MAIN_WF["nodes"] if n["name"] == "Analyse Message")
    assert analyse["parameters"]["retryOnFail"] is True
    assert analyse["parameters"]["maxTries"] == 3


def test_sub_workflow_is_log_only():
    # Superseded by Phase 4: the sub-workflow now calls POST /alerts
    # and the backend owns Telegram delivery. See test_phase4.py for
    # the current assertions. This test only keeps the trigger check.
    trigger = SUB_WF["nodes"][0]
    assert trigger["type"] == "n8n-nodes-base.executeWorkflowTrigger"
    assert any(n["name"] == "Send Alert" for n in SUB_WF["nodes"])
