"""Phase 2 tests — ML, risk, explanation, threat intel, full API."""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

from fastapi.testclient import TestClient

from app.analyzers.schemas import AnalysisResult
from app.explain import explain, rule_explanation
from app.main import app
from app.ml_model import predict_text, predict_url
from app.risk import compute_risk, risk_level
from app.threat_intel import check_virustotal

client = TestClient(app)

SPAM = "Free entry in 2 a wkly comp to win FA Cup final tkts. Text FA to 87121 now!"
HAM = "Hi, can we meet tomorrow at 10am to review the project plan? Thanks!"


def test_risk_levels():
    assert risk_level(0) == "Low"
    assert risk_level(29) == "Low"
    assert risk_level(30) == "Suspicious"
    assert risk_level(60) == "High"
    assert risk_level(80) == "Critical"
    assert risk_level(100) == "Critical"


def test_ml_text_spam_vs_ham():
    spam = predict_text(SPAM)
    ham = predict_text(HAM)
    assert spam is not None and ham is not None
    assert spam["proba_spam"] > 0.5
    assert ham["proba_spam"] < 0.5
    assert spam["proba_spam"] > ham["proba_spam"]


def test_ml_url_phishing_vs_safe():
    phish = predict_url("http://192.168.1.10/login-verify")
    safe = predict_url("https://github.com/about")
    assert phish is not None and safe is not None
    assert phish["proba_phishing"] > safe["proba_phishing"]


def test_risk_is_deterministic_and_signal_based():
    analysis = AnalysisResult(content_type="text", extracted_text=SPAM)
    analysis.add("urgent_payment", "high", "Urgent payment request", "pay now")
    analysis.add("credential_request", "high", "Request for credentials", "password")
    score1, level1, _ = compute_risk(analysis, {"proba_spam": 0.9}, [])
    score2, _, _ = compute_risk(analysis, {"proba_spam": 0.9}, [])
    assert score1 == score2
    assert score1 >= 60  # deterministic floor for credential + urgent
    assert level1 in ("High", "Critical")

    clean = AnalysisResult(content_type="text", extracted_text=HAM)
    score_c, level_c, _ = compute_risk(clean, {"proba_spam": 0.05}, [])
    assert score_c < 30
    assert level_c == "Low"


def test_threat_intel_without_key_is_unknown():
    r = check_virustotal("https://example.com")
    assert r["verdict"] == "unknown"
    assert "No VirusTotal API key" in r["detail"]


def test_explanation_lists_indicators_and_advice():
    analysis = AnalysisResult(content_type="text", extracted_text=SPAM)
    analysis.add("urgent_payment", "high", "Urgent payment request", "pay now")
    text, source = explain(analysis, 75, "High", {"ml_text": 30}, {"proba_spam": 0.9})
    assert source == "rules"  # no LLM key in tests
    assert "75" in text
    assert "Urgent payment" in text


def test_full_api_phishing_message():
    r = client.post("/analyse", json={
        "message_id": "test-phase2-1",
        "text": "Hello, this is your bank support team. Your account will be closed today. "
                "Pay now and send your password urgently. http://192.168.1.10/login",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["risk_score"] >= 60
    assert body["risk_level"] in ("High", "Critical")
    assert body["verdict"] == "malicious"
    assert body["ml_text"] is not None
    assert body["explanation"]
    assert body["explanation_source"] == "rules"


def test_full_api_safe_message_is_low():
    r = client.post("/analyse", json={"text": HAM})
    assert r.status_code == 200
    body = r.json()
    assert body["risk_score"] < 30
    assert body["risk_level"] == "Low"
    assert body["verdict"] == "safe"
