"""Phase 4 — Telegram alert delivery.

One place owns sending: the backend. The n8n Notify sub-workflow
calls POST /alerts instead of duplicating Telegram logic.

Honesty rules, enforced here and in the API:
- No bot token or no chat id configured -> delivered=False with a
  clear error; the alert is recorded as log-only, never claimed sent.
- Telegram answers ok=false or the request fails -> delivered=False
  with Telegram's error text; again recorded, never claimed sent.
- delivered=True only when Telegram returns {"ok": true}.

httpx uses trust_env=False: this machine's proxy environment
variables break httpx URL parsing (see Phase 3), and Telegram must
never be routed through a proxy configured in the environment.
"""

import httpx

from .config import settings

TELEGRAM_API = "https://api.telegram.org"


def format_alert_text(alert: dict) -> str:
    """Short plain-text alert. No parse_mode, so nothing in the
    message content can break Telegram's formatting."""
    lines = [
        f"WhatsApp Guardian — {str(alert.get('severity', 'info')).upper()}",
        f"Message: {alert.get('message_id', '')}",
        f"Risk: {alert.get('risk_score')} ({alert.get('risk_level', 'unknown')})",
        f"Verdict: {alert.get('verdict', 'unknown')}",
        f"Action: {alert.get('action', '')}",
    ]
    explanation = (alert.get("explanation") or "").strip()
    if explanation:
        lines.append(explanation[:500])
    lines.append("Do not click links or share passwords / OTPs.")
    return "\n".join(lines)


def send_telegram_alert(alert: dict) -> dict:
    """Attempt one Telegram send. Always returns a result dict;
    never raises for a missing key or a failed request."""
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id
    if not token:
        return {"channel": "log", "delivered": False,
                "error": "telegram_bot_token is not configured"}
    if not chat_id:
        return {"channel": "log", "delivered": False,
                "error": "telegram_chat_id is not configured"}
    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    try:
        resp = httpx.post(
            url,
            json={"chat_id": chat_id, "text": format_alert_text(alert)},
            timeout=10,
            trust_env=False,
        )
    except Exception as exc:  # network down, DNS, timeout, ...
        return {"channel": "log", "delivered": False,
                "error": f"telegram request failed: {exc}"}
    try:
        payload = resp.json()
    except Exception:
        payload = {}
    if resp.status_code == 200 and payload.get("ok") is True:
        return {"channel": "telegram", "delivered": True, "error": None,
                "telegram_message_id": (payload.get("result") or {}).get("message_id")}
    detail = payload.get("description") or f"HTTP {resp.status_code}"
    return {"channel": "log", "delivered": False,
            "error": f"telegram rejected the message: {detail}"}
