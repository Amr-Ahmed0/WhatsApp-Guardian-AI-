"""Phase 3 — endpoints the n8n workflow uses.

- GET  /messages/{message_id} — dedup check: has this message been
  seen (and analysed) already? Never raises for an unknown id; it
  answers exists=false.
- POST /ingest — the n8n workflow records its routing decision here:
  the analysis result plus verdict and quarantine flag. Idempotent
  by message_id: a second ingest of the same id returns
  duplicate=true and stores nothing new, so re-deliveries and
  workflow retries cannot double-count a message.

Both are best-effort storage for the workflow; analysis itself stays
in POST /analyse (Phases 1-2).
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .database import SessionLocal, init_db
from .models import AnalysisRecord, MessageRecord

router = APIRouter()


class IngestPayload(BaseModel):
    message_id: str
    sender: str = "unknown"
    content_type: str = "text"
    text: str = ""
    source: str = "simulator"
    risk_score: int | None = None
    risk_level: str = "unknown"
    verdict: str = "unknown"
    quarantined: bool = False
    status: str = "ok"
    explanation: str = ""


@router.get("/messages/{message_id}")
def get_message(message_id: str):
    init_db()
    db = SessionLocal()
    try:
        msg = db.query(MessageRecord).filter_by(message_id=message_id).first()
        if msg is None:
            return {"message_id": message_id, "exists": False, "analysis": None}
        row = (
            db.query(AnalysisRecord)
            .filter_by(message_id=message_id)
            .order_by(AnalysisRecord.id.desc())
            .first()
        )
        analysis = None
        if row is not None:
            analysis = {
                "risk_score": row.risk_score,
                "risk_level": row.risk_level,
                "verdict": row.verdict,
                "quarantined": row.quarantined,
                "status": row.status,
            }
        return {
            "message_id": message_id,
            "exists": True,
            "sender": msg.sender,
            "content_type": msg.content_type,
            "source": msg.source,
            "analysis": analysis,
        }
    finally:
        db.close()


@router.post("/ingest")
def ingest(payload: IngestPayload):
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(MessageRecord).filter_by(
            message_id=payload.message_id).first()
        if existing is not None:
            return {
                "stored": False,
                "duplicate": True,
                "message_id": payload.message_id,
                "detail": "message_id already ingested",
            }
        quarantined = payload.quarantined or payload.verdict == "malicious"
        db.add(MessageRecord(
            message_id=payload.message_id,
            sender=payload.sender,
            content_type=payload.content_type,
            text=payload.text[:2000],
            source=payload.source,
        ))
        db.add(AnalysisRecord(
            message_id=payload.message_id,
            risk_score=payload.risk_score,
            risk_level=payload.risk_level,
            verdict=payload.verdict,
            quarantined=quarantined,
            status=payload.status,
        ))
        db.commit()
        return {
            "stored": True,
            "duplicate": False,
            "message_id": payload.message_id,
            "verdict": payload.verdict,
            "quarantined": quarantined,
        }
    finally:
        db.close()
