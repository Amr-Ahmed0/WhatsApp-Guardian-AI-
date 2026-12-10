"""Threat intelligence — VirusTotal, URLhaus, Google Safe Browsing.

All three are optional and best-effort. With no key configured the
verdict is always "unknown" — never invented. No private files are
ever uploaded; only URLs are queried, with a short timeout, and
rate-limit / error responses are reported as unknown.
"""

import base64

import httpx

from .config import settings


def _vt_url_id(url: str) -> str:
    return base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")


def check_virustotal(url: str) -> dict:
    if not settings.virustotal_api_key:
        return {"service": "virustotal", "verdict": "unknown",
                "detail": "No VirusTotal API key configured"}
    try:
        resp = httpx.get(
            f"https://www.virustotal.com/api/v3/urls/{_vt_url_id(url)}",
            headers={"x-apikey": settings.virustotal_api_key},
            timeout=8, trust_env=False,
        )
        if resp.status_code == 429:
            return {"service": "virustotal", "verdict": "unknown",
                    "detail": "VirusTotal rate limit (429)"}
        if resp.status_code != 200:
            return {"service": "virustotal", "verdict": "unknown",
                    "detail": f"VirusTotal HTTP {resp.status_code}"}
        stats = resp.json().get("data", {}).get("attributes", {}).get("last_analysis_stats", {})
        malicious = int(stats.get("malicious", 0))
        verdict = "malicious" if malicious > 0 else "clean"
        return {"service": "virustotal", "verdict": verdict,
                "detail": f"malicious={malicious}, suspicious={stats.get('suspicious', 0)}"}
    except Exception as exc:
        return {"service": "virustotal", "verdict": "unknown", "detail": str(exc)}


def check_urlhaus(url: str) -> dict:
    # URLhaus has a public API endpoint; no key is required for lookups.
    try:
        resp = httpx.post(
            "https://urlhaus-api.abuse.ch/v1/url/",
            data={"url": url},
            timeout=8, trust_env=False,
        )
        if resp.status_code != 200:
            return {"service": "urlhaus", "verdict": "unknown",
                    "detail": f"URLhaus HTTP {resp.status_code}"}
        data = resp.json()
        if data.get("query_status") == "ok":
            return {"service": "urlhaus", "verdict": "malicious",
                    "detail": f"threat={data.get('threat')}"}
        return {"service": "urlhaus", "verdict": "clean",
                "detail": f"query_status={data.get('query_status')}"}
    except Exception as exc:
        return {"service": "urlhaus", "verdict": "unknown", "detail": str(exc)}


def check_safe_browsing(url: str) -> dict:
    if not settings.google_safe_browsing_api_key:
        return {"service": "google_safe_browsing", "verdict": "unknown",
                "detail": "No Google Safe Browsing API key configured"}
    try:
        resp = httpx.post(
            "https://safebrowsing.googleapis.com/v4/threatMatches:find"
            f"?key={settings.google_safe_browsing_api_key}",
            json={
                "client": {"clientId": "whatsapp-guardian-ai", "clientVersion": "0.1.0"},
                "threatInfo": {
                    "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"],
                    "platformTypes": ["ANY_PLATFORM"],
                    "threatEntryTypes": ["URL"],
                    "threatEntries": [{"url": url}],
                },
            },
            timeout=8, trust_env=False,
        )
        if resp.status_code != 200:
            return {"service": "google_safe_browsing", "verdict": "unknown",
                    "detail": f"Safe Browsing HTTP {resp.status_code}"}
        matches = resp.json().get("matches", [])
        if matches:
            return {"service": "google_safe_browsing", "verdict": "malicious",
                    "detail": f"threatType={matches[0].get('threatType')}"}
        return {"service": "google_safe_browsing", "verdict": "clean", "detail": "no matches"}
    except Exception as exc:
        return {"service": "google_safe_browsing", "verdict": "unknown", "detail": str(exc)}


def check_url(url: str) -> list[dict]:
    """Check all configured services for one URL. URLhaus is tried
    even without a key (public lookup); the others need their key."""
    return [check_virustotal(url), check_urlhaus(url), check_safe_browsing(url)]
