"""Phase 2 API — POST /analyse (text JSON) and /analyse/file (upload).

Both return the full result: Phase 1 indicators + ML predictions,
risk score/level, verdict, threat-intel, and explanation.
Verdict mapping: Low -> safe, Suspicious -> suspicious,
High/Critical -> malicious. Unknown / failed content is never
reported as safe.
"""

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .analyzers import analyze_file, analyze_text_message
from .analyzers.schemas import AnalysisResult
from .explain import explain
from .ml_model import predict_text, predict_url
from .risk import compute_risk
from .threat_intel import check_url

router = APIRouter()


class TextMessage(BaseModel):
    message_id: str = ""
    sender: str = ""
    text: str = ""
    source: str = "simulator"


class FullAnalysisResult(AnalysisResult):
    ml_text: dict | None = None
    ml_urls: list[dict | None] = []
    risk_score: int = 0
    risk_level: str = "Low"
    verdict: str = "unknown"
    risk_breakdown: dict = {}
    threat_intel: list[dict] = []
    explanation: str = ""
    explanation_source: str = "rules"


def _verdict(level: str) -> str:
    return {"Low": "safe", "Suspicious": "suspicious",
            "High": "malicious", "Critical": "malicious"}.get(level, "unknown")


def _enrich(result: AnalysisResult) -> FullAnalysisResult:
    text = result.extracted_text or ""
    text_ml = predict_text(text) if text else None
    urls = result.metadata.get("urls", []) or []
    url_ml = [predict_url(u) for u in urls[:3]]
    intel: list[dict] = []
    for url in urls[:3]:
        intel.extend(check_url(url))
    intel_malicious = any(i.get("verdict") == "malicious" for i in intel)
    score, level, breakdown = compute_risk(result, text_ml, url_ml, intel_malicious)
    explanation, source = explain(result, score, level, breakdown, text_ml)
    full = FullAnalysisResult(
        **result.model_dump(),
        ml_text=text_ml,
        ml_urls=url_ml,
        risk_score=score,
        risk_level=level,
        verdict=_verdict(level),
        risk_breakdown=breakdown,
        threat_intel=intel,
        explanation=explanation,
        explanation_source=source,
    )
    _save_to_db(full)
    return full


def _save_to_db(full: FullAnalysisResult) -> None:
    """Best-effort audit save — analysis must not fail if the DB does.
    Skipped for anonymous analyses (no message_id) to avoid
    unique-constraint collisions on a placeholder id."""
    if full.metadata.get("message_id", "unknown") in ("", "unknown"):
        return
    try:
        from .database import SessionLocal, init_db
        from .models import AnalysisRecord, MessageRecord

        init_db()
        db = SessionLocal()
        try:
            db.add(MessageRecord(
                message_id=full.metadata.get("message_id", "unknown"),
                sender=full.metadata.get("sender", "unknown"),
                content_type=full.content_type,
                text=full.extracted_text[:2000],
                source=full.metadata.get("source", "simulator"),
            ))
            db.add(AnalysisRecord(
                message_id=full.metadata.get("message_id", "unknown"),
                risk_score=full.risk_score,
                risk_level=full.risk_level,
                verdict=full.verdict,
                quarantined=full.verdict == "malicious",
                status=full.status,
            ))
            db.commit()
        finally:
            db.close()
    except Exception:
        pass


@router.post("/analyse", response_model=FullAnalysisResult)
def analyse_text_message(payload: TextMessage):
    if not payload.text:
        raise HTTPException(status_code=400, detail="text is required")
    result = analyze_text_message(payload.text)
    result.metadata.update({
        "message_id": payload.message_id or "unknown",
        "sender": payload.sender or "unknown",
        "source": payload.source,
    })
    return _enrich(result)


@router.post("/analyse/file", response_model=FullAnalysisResult)
async def analyse_file_upload(file: UploadFile = File(...)):
    data = await file.read()
    result = analyze_file(data, file.filename or "upload")
    if result.status == "failed" and result.errors:
        raise HTTPException(status_code=400, detail=result.errors[0])
    result.metadata.update({
        "message_id": "unknown",
        "sender": "unknown",
        "source": "simulator",
    })
    return _enrich(result)
