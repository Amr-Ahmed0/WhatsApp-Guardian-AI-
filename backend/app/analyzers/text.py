"""Text analysis — suspicious phrases and social-engineering patterns.

Rule-based only in Phase 1. No ML, no verdict: it reports the
indicators it found, with the matched excerpt as evidence.
English + Arabic patterns, because WhatsApp messages here are mixed.
"""

import re

from .schemas import AnalysisResult

# (code, severity, description, patterns)
PATTERNS: list[tuple[str, str, str, list[str]]] = [
    (
        "urgent_payment",
        "high",
        "Urgent payment request",
        [
            r"pay (now|immediately|urgently|today)",
            r"transfer (money|funds) (now|immediately|urgently)",
            r"urgent(ly)? (pay|payment|transfer|send)",
            r"حوّل (الآن|فورا|فوراً|الان)",
            r"ادفع (الآن|فورا|فوراً|الان)",
            r"مستعجل.*(حوّل|ادفع|تحويل)",
        ],
    ),
    (
        "credential_request",
        "high",
        "Request for credentials / OTP / password",
        [
            r"(send|share|give|enter|confirm) (me )?(your )?(password|otp|pin|verification code|bank (details|account))",
            r"your (password|otp|pin|verification code)",
            r"أرسل (كلمة المرور|الرقم السري|رمز التحقق|كود التحقق)",
            r"كلمة المرور|رمز التحقق|كود التحقق",
        ],
    ),
    (
        "impersonation",
        "medium",
        "Impersonation indicator — claims to be a bank / support / official",
        [
            r"(this is|i am|we are).{0,40}(bank|support team|customer service|whatsapp (team|support)|official)",
            r"from (your bank|whatsapp|meta|the bank)",
            r"أنا من (البنك|الدعم|خدمة العملاء|واتساب)",
            r"فريق (الدعم|البنك|واتساب)",
        ],
    ),
    (
        "account_threat",
        "medium",
        "Threat to close / block / suspend an account",
        [
            r"your account will be (closed|blocked|suspended|deleted)",
            r"account (closure|suspension|blocked)",
            r"سيتم (إغلاق|حظر|تعليق|حذف) حسابك",
            r"حسابك (سيتم إغلاقه|مغلق|محظور)",
        ],
    ),
    (
        "suspicious_instruction",
        "medium",
        "Suspicious instruction — click / download / disable security",
        [
            r"click (the )?(link|here) (to|and)",
            r"download (the )?(app|file|attachment)",
            r"disable (your )?(antivirus|security|two[- ]factor)",
            r"اضغط (على )?(الرابط|هنا)",
            r"حمّل (التطبيق|الملف|المرفق)",
            r"عطّل (الحماية|مضاد الفيروسات)",
        ],
    ),
    (
        "prize_scam",
        "medium",
        "Prize / lottery / free-money lure",
        [
            r"(you (have )?won|congratulations.{0,30}(won|prize|winner))",
            r"(free (money|gift|prize|iphone))",
            r"مبروك (فزت|ربحت|كسبت)",
            r"(فزت|ربحت) بـ ?(جائزة|مبلغ)",
        ],
    ),
]


def analyze_text(text: str, content_type: str = "text") -> AnalysisResult:
    result = AnalysisResult(content_type=content_type, extracted_text=text or "")
    if not text:
        result.status = "ok"
        return result
    lowered = text.lower()
    for code, severity, description, patterns in PATTERNS:
        for pattern in patterns:
            match = re.search(pattern, lowered, re.IGNORECASE)
            if match:
                result.add(code, severity, description, match.group(0))
                break  # one indicator per code, per message
    result.status = "ok"
    return result
