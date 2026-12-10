"""Phase 4 — alerts, stats, message list, dashboard page.

- POST /alerts — record one alert and try Telegram delivery.
  The response says honestly whether it was delivered.
- GET /stats — counts computed from the database, never invented.
- GET /messages — recent messages with their latest analysis.
- GET /dashboard — a plain HTML page rendering /stats and the
  recent messages. Empty database -> "no messages yet", not zeros
  dressed up as activity.
"""

import html

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func

from .alerts import send_telegram_alert
from .database import SessionLocal, init_db
from .models import AlertRecord, AnalysisRecord, MessageRecord

router = APIRouter()


class AlertPayload(BaseModel):
    message_id: str
    severity: str = "info"
    risk_score: int | None = None
    risk_level: str = "unknown"
    verdict: str = "unknown"
    action: str = ""
    explanation: str = ""


def _stats_dict(db) -> dict:
    total = db.query(func.count(MessageRecord.id)).scalar() or 0
    by_verdict = {
        row[0]: row[1]
        for row in db.query(AnalysisRecord.verdict, func.count(AnalysisRecord.id))
        .group_by(AnalysisRecord.verdict)
        .all()
    }
    by_level = {
        row[0]: row[1]
        for row in db.query(AnalysisRecord.risk_level, func.count(AnalysisRecord.id))
        .group_by(AnalysisRecord.risk_level)
        .all()
    }
    quarantined = (
        db.query(func.count(AnalysisRecord.id))
        .filter(AnalysisRecord.quarantined.is_(True))
        .scalar()
        or 0
    )
    alerts_total = db.query(func.count(AlertRecord.id)).scalar() or 0
    alerts_delivered = (
        db.query(func.count(AlertRecord.id))
        .filter(AlertRecord.delivered.is_(True))
        .scalar()
        or 0
    )
    return {
        "total_messages": total,
        "by_verdict": by_verdict,
        "by_risk_level": by_level,
        "quarantined": quarantined,
        "alerts_total": alerts_total,
        "alerts_delivered": alerts_delivered,
        "alerts_log_only": alerts_total - alerts_delivered,
    }


def _recent_messages(db, limit: int) -> list[dict]:
    rows = (
        db.query(MessageRecord)
        .order_by(MessageRecord.received_at.desc(), MessageRecord.id.desc())
        .limit(limit)
        .all()
    )
    out = []
    for msg in rows:
        row = (
            db.query(AnalysisRecord)
            .filter_by(message_id=msg.message_id)
            .order_by(AnalysisRecord.id.desc())
            .first()
        )
        out.append({
            "message_id": msg.message_id,
            "sender": msg.sender,
            "content_type": msg.content_type,
            "source": msg.source,
            "received_at": msg.received_at.isoformat() if msg.received_at else None,
            "analysis": None if row is None else {
                "risk_score": row.risk_score,
                "risk_level": row.risk_level,
                "verdict": row.verdict,
                "quarantined": row.quarantined,
                "status": row.status,
            },
        })
    return out


@router.post("/alerts")
def create_alert(payload: AlertPayload):
    init_db()
    result = send_telegram_alert(payload.model_dump())
    db = SessionLocal()
    try:
        rec = AlertRecord(
            message_id=payload.message_id,
            severity=payload.severity,
            risk_score=payload.risk_score,
            risk_level=payload.risk_level,
            verdict=payload.verdict,
            action=payload.action,
            channel=result["channel"],
            delivered=result["delivered"],
            error=result.get("error"),
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return {
            "id": rec.id,
            "message_id": rec.message_id,
            "severity": rec.severity,
            "channel": rec.channel,
            "delivered": rec.delivered,
            "error": rec.error,
        }
    finally:
        db.close()


@router.get("/stats")
def stats():
    init_db()
    db = SessionLocal()
    try:
        return _stats_dict(db)
    finally:
        db.close()


@router.get("/messages")
def list_messages(limit: int = 20):
    init_db()
    limit = max(1, min(limit, 100))
    db = SessionLocal()
    try:
        return {"messages": _recent_messages(db, limit)}
    finally:
        db.close()


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    init_db()
    db = SessionLocal()
    try:
        s = _stats_dict(db)
        msgs = _recent_messages(db, 20)
        quarantined = [
            m for m in msgs if m["analysis"] and m["analysis"]["quarantined"]
        ]
    finally:
        db.close()

    def esc(v) -> str:
        return html.escape("" if v is None else str(v))

    verdict_rows = "".join(
        f"<tr><td>{esc(k)}</td><td>{v}</td></tr>"
        for k, v in sorted(s["by_verdict"].items())
    ) or "<tr><td colspan='2'>no analyses yet</td></tr>"
    level_rows = "".join(
        f"<tr><td>{esc(k)}</td><td>{v}</td></tr>"
        for k, v in sorted(s["by_risk_level"].items())
    ) or "<tr><td colspan='2'>no analyses yet</td></tr>"
    if msgs:
        msg_rows = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                esc(m["message_id"]), esc(m["sender"]),
                esc(m["analysis"]["verdict"]) if m["analysis"] else "—",
                esc(m["analysis"]["risk_score"]) if m["analysis"] else "—",
                esc(m["analysis"]["risk_level"]) if m["analysis"] else "—",
                "yes" if m["analysis"] and m["analysis"]["quarantined"] else "no",
            )
            for m in msgs
        )
    else:
        msg_rows = "<tr><td colspan='6'>no messages yet — send one through the webhook or the simulator first.</td></tr>"
    quar_rows = "".join(
        f"<tr><td>{esc(m['message_id'])}</td><td>{esc(m['sender'])}</td>"
        f"<td>{esc(m['analysis']['risk_score'])}</td></tr>"
        for m in quarantined
    ) or "<tr><td colspan='3'>nothing quarantined</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>WhatsApp Guardian — Dashboard</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#222}}
h1{{font-size:1.4rem}} h2{{font-size:1.1rem;margin-top:2rem}}
.cards{{display:flex;gap:1rem;flex-wrap:wrap}}
.card{{border:1px solid #ccc;border-radius:8px;padding:0.8rem 1.2rem;min-width:120px}}
.card b{{font-size:1.4rem;display:block}}
table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #ddd;padding:0.4rem 0.6rem;text-align:left}}
</style></head><body>
<h1>WhatsApp Guardian — Dashboard</h1>
<p>All numbers come from the database. Nothing here is simulated.</p>
<div class="cards">
<div class="card"><b>{s["total_messages"]}</b>messages</div>
<div class="card"><b>{s["quarantined"]}</b>quarantined</div>
<div class="card"><b>{s["alerts_delivered"]}</b>alerts delivered (Telegram)</div>
<div class="card"><b>{s["alerts_log_only"]}</b>alerts log-only</div>
</div>
<h2>By verdict</h2><table>{verdict_rows}</table>
<h2>By risk level</h2><table>{level_rows}</table>
<h2>Quarantined</h2><table><tr><th>message</th><th>sender</th><th>risk</th></tr>{quar_rows}</table>
<h2>Recent messages</h2>
<table><tr><th>message</th><th>sender</th><th>verdict</th><th>risk</th><th>level</th><th>quarantined</th></tr>{msg_rows}</table>
</body></html>"""
