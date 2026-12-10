"""Central risk engine — score 0-100 from real signals only.

Formula (documented in docs/MODEL.md, no randomness):
  ML text probability      x 35   (0-35)
  ML URL probability (max) x 20   (0-20, 0 if no URLs)
  Indicators: high +12 each (cap 30), medium +6 each (cap 18),
              low +2 each (cap 6)
  Sum is capped at 100.

Deterministic floors (rules override ML, never the other way):
  credential_request + urgent_payment        -> at least 60
  credential_request + ip_url                -> at least 70
  suspicious_pdf_structure                   -> at least 60
  threat-intel verdict "malicious"           -> at least 80

Levels: 0-29 Low, 30-59 Suspicious, 60-79 High, 80-100 Critical.
"""

from .analyzers.schemas import AnalysisResult


def risk_level(score: int) -> str:
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 30:
        return "Suspicious"
    return "Low"


def compute_risk(
    analysis: AnalysisResult,
    text_ml: dict | None = None,
    url_ml: list[dict | None] | None = None,
    intel_malicious: bool = False,
) -> tuple[int, str, dict]:
    """Return (score, level, breakdown)."""
    breakdown: dict = {}

    text_score = 0.0
    if text_ml:
        text_score = round(text_ml.get("proba_spam", 0.0) * 35, 1)
    breakdown["ml_text"] = text_score

    url_score = 0.0
    if url_ml:
        probs = [u.get("proba_phishing", 0.0) for u in url_ml if u]
        if probs:
            url_score = round(max(probs) * 20, 1)
    breakdown["ml_url"] = url_score

    high = sum(1 for i in analysis.indicators if i.severity == "high")
    medium = sum(1 for i in analysis.indicators if i.severity == "medium")
    low = sum(1 for i in analysis.indicators if i.severity == "low")
    ind_score = min(high * 12, 30) + min(medium * 6, 18) + min(low * 2, 6)
    breakdown["indicators"] = ind_score
    breakdown["indicator_counts"] = {"high": high, "medium": medium, "low": low}

    score = int(round(text_score + url_score + ind_score))
    codes = {i.code for i in analysis.indicators}

    if "credential_request" in codes and "urgent_payment" in codes:
        score = max(score, 60)
    if "credential_request" in codes and "ip_url" in codes:
        score = max(score, 70)
    if "suspicious_pdf_structure" in codes:
        score = max(score, 60)
    if intel_malicious:
        score = max(score, 80)

    score = max(0, min(100, score))
    return score, risk_level(score), breakdown
