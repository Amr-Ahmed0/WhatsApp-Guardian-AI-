"""Standardized analysis result — every analyzer returns this shape."""

from pydantic import BaseModel, Field


class Indicator(BaseModel):
    code: str = Field(description="Stable code, e.g. urgent_payment")
    severity: str = Field(description="low | medium | high")
    description: str
    evidence: str = Field(default="", description="Short matched excerpt, truncated")


class AnalysisResult(BaseModel):
    content_type: str
    extracted_text: str = ""
    indicators: list[Indicator] = []
    status: str = Field(default="ok", description="ok | partial | failed | unavailable")
    errors: list[str] = []
    metadata: dict = {}

    def add(self, code: str, severity: str, description: str, evidence: str = "") -> None:
        self.indicators.append(
            Indicator(
                code=code,
                severity=severity,
                description=description,
                evidence=evidence[:200],
            )
        )
