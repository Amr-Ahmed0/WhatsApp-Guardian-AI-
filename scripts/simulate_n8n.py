#!/usr/bin/env python3
"""Simulate the Phase 3 n8n workflow against the live FastAPI backend.

This runs the *same* routing logic as n8n/workflows/whatsapp-guardian-main.json
(webhook -> validate -> dedup -> analyse -> route -> ingest), so the
end-to-end behaviour can be verified without a running n8n instance.

Usage:
  python scripts/simulate_n8n.py --backend http://localhost:8000 --scenario all
  python scripts/simulate_n8n.py --backend http://localhost:8000 --scenario malicious
  python scripts/simulate_n8n.py --backend http://localhost:9 --scenario api-down

Scenarios: safe, suspicious, malicious, duplicate, api-down, all.
Exit code 0 only if every scenario routes as expected.
"""

import argparse
import sys
import uuid

import httpx

ROUTES = {
    "safe": ("allowed", 200),
    "suspicious": ("user_review_required", 202),
    "malicious": ("quarantined", 200),
    "unknown": ("manual_review", 202),
}


def route(verdict: str) -> tuple[str, int]:
    """Same decision table as the n8n Switch node. Unknown verdicts
    (including API failure) are never routed to Safe."""
    return ROUTES.get(verdict, ("manual_review", 202))


SCENARIOS = {
    "safe": {
        "message_id": "sim-safe-1",
        "sender": "+201000000001",
        "text": "Hi, can we meet tomorrow at 10am to review the project plan? Thanks!",
        "source": "simulator",
        "expect": "safe",
    },
    "suspicious": {
        "message_id": "sim-susp-1",
        "sender": "+201000000002",
        "text": "Congratulations! You have won a free prize. Click the link to claim your gift now.",
        "source": "simulator",
        "expect": "suspicious",
    },
    "malicious": {
        "message_id": "sim-mal-1",
        "sender": "+201000000003",
        "text": "Hello, this is your bank support team. Your account will be closed today. "
                "Pay now and send your password urgently. http://192.168.1.10/login",
        "source": "simulator",
        "expect": "malicious",
    },
}


def run_message(backend: str, payload: dict) -> dict:
    """One pass through the workflow. Returns the routing decision."""
    # 1. Validate
    if not payload.get("message_id") or not payload.get("text"):
        return {"status": "rejected", "verdict": "unknown", "action": "rejected"}
    # 2. Dedup check
    try:
        r = httpx.get(f"{backend}/messages/{payload['message_id']}", timeout=10, trust_env=False)
        if r.status_code == 200 and r.json().get("exists"):
            return {"status": "duplicate", "verdict": "unknown", "action": "duplicate"}
    except httpx.RequestError:
        pass  # dedup failure must not block analysis; ingest is idempotent
    # 3. Analyse (with retries, like the n8n HTTP node)
    analysis = None
    for attempt in range(3):
        try:
            r = httpx.post(f"{backend}/analyse", json=payload, timeout=30, trust_env=False)
            if r.status_code == 200:
                analysis = r.json()
                break
        except httpx.RequestError:
            analysis = None
    # 4. Route — API failure goes to Unknown, never Safe
    if analysis is None or not analysis.get("verdict"):
        verdict, risk_score, risk_level = "unknown", None, "unknown"
        status, action = "manual_review", "manual_review"
        explanation = "analysis service unavailable or returned an error"
    else:
        verdict = analysis["verdict"]
        risk_score, risk_level = analysis["risk_score"], analysis["risk_level"]
        explanation = analysis.get("explanation", "")
        action, _ = route(verdict)
        status = "quarantined" if verdict == "malicious" else action
    # 5. Store the routing decision (idempotent)
    try:
        httpx.post(f"{backend}/ingest", json={
            "message_id": payload["message_id"], "sender": payload.get("sender", "unknown"),
            "content_type": "text", "text": payload["text"], "source": payload.get("source", "simulator"),
            "risk_score": risk_score, "risk_level": risk_level, "verdict": verdict,
            "quarantined": verdict == "malicious", "status": "failed" if analysis is None else "ok",
            "explanation": explanation,
        }, timeout=10, trust_env=False)
    except httpx.RequestError:
        pass
    return {
        "status": status, "verdict": verdict, "risk_score": risk_score,
        "risk_level": risk_level, "action": action,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="http://localhost:8000")
    ap.add_argument("--scenario", default="all",
                    choices=["safe", "suspicious", "malicious", "duplicate", "api-down", "all"])
    args = ap.parse_args()

    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    failed = 0
    for name in names:
        if name == "duplicate":
            payload = dict(SCENARIOS["malicious"])
            payload["message_id"] = f"sim-dup-{uuid.uuid4().hex[:8]}"
            first = run_message(args.backend, payload)
            second = run_message(args.backend, payload)
            ok = second["action"] == "duplicate"
            print(f"duplicate: first={first['verdict']} second={second['action']} -> {'OK' if ok else 'FAIL'}")
            failed += 0 if ok else 1
            continue
        if name == "api-down":
            payload = dict(SCENARIOS["malicious"])
            payload["message_id"] = f"sim-down-{uuid.uuid4().hex[:8]}"
            res = run_message("http://localhost:9", payload)
            ok = res["verdict"] == "unknown" and res["action"] == "manual_review"
            print(f"api-down: verdict={res['verdict']} action={res['action']} -> {'OK' if ok else 'FAIL'}")
            failed += 0 if ok else 1
            continue
        payload = dict(SCENARIOS[name])
        res = run_message(args.backend, payload)
        ok = res["verdict"] == SCENARIOS[name]["expect"]
        print(f"{name}: risk={res['risk_score']} {res['risk_level']} verdict={res['verdict']} "
              f"action={res['action']} -> {'OK' if ok else 'FAIL (expected ' + SCENARIOS[name]['expect'] + ')'}")
        failed += 0 if ok else 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
