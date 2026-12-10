"""Minimal audit tables for Phases 0-4.

They store *that* a message was received and *that* an analysis row
exists. risk_score / risk_level / verdict are filled by Phases 1-2
and must stay NULL / "unknown" until then. Unknown content is never
classified as safe. Phase 3 adds `verdict` and `quarantined` to the
analysis row — the n8n workflow records its routing decision here.
Phase 4 adds `alerts`: every notification attempt, with `delivered`
true only when Telegram really accepted the message.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class MessageRecord(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    message_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    sender: Mapped[str] = mapped_column(String(255), default="unknown")
    content_type: Mapped[str] = mapped_column(String(50), default="text")
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), default="simulator")
    received_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AnalysisRecord(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    message_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("messages.message_id"), index=True
    )
    # NULL until Phases 1-2 implement real scoring.
    risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="unknown")
    # Phase 2 verdict: safe / suspicious / malicious / unknown.
    verdict: Mapped[str] = mapped_column(String(20), default="unknown")
    # Phase 3: set by the n8n MALICIOUS branch (or explicit ingest flag).
    quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AlertRecord(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    message_id: Mapped[str] = mapped_column(String(255), index=True)
    severity: Mapped[str] = mapped_column(String(20), default="info")
    risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="unknown")
    verdict: Mapped[str] = mapped_column(String(20), default="unknown")
    action: Mapped[str] = mapped_column(String(50), default="")
    # 'telegram' when the message was really accepted by Telegram,
    # 'log' when it was only recorded (no token / send failed).
    channel: Mapped[str] = mapped_column(String(20), default="log")
    # True ONLY when Telegram returned ok=true for this alert.
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
