"""URL analysis — extraction, domain parsing, suspicious patterns.

HTTPS is NOT treated as safe. Reputation is reported as "unknown"
when no threat-intelligence key is configured — never faked.
"""

import ipaddress
import re
from urllib.parse import urlparse

import httpx

from ..config import settings
from .schemas import AnalysisResult

URL_RE = re.compile(r"https?://[^\s<>\")\]]+|www\.[^\s<>\")\]]+", re.IGNORECASE)

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "rebrand.ly", "cutt.ly", "shorte.st", "adf.ly",
}

SUSPICIOUS_TLDS = {"xyz", "top", "club", "online", "site", "buzz", "tk", "ml", "ga"}


def extract_urls(text: str) -> list[str]:
    return URL_RE.findall(text or "")


def _host(url: str) -> str:
    parsed = urlparse(url if "://" in url else f"http://{url}")
    return (parsed.hostname or "").lower()


def analyze_url(url: str) -> list[dict]:
    """Return a list of indicator dicts for one URL."""
    indicators: list[dict] = []
    host = _host(url)
    parsed = urlparse(url if "://" in url else f"http://{url}")

    if not host:
        indicators.append(("invalid_url", "low", "URL has no parseable host", url))
        return indicators

    # IP-based URL
    try:
        ipaddress.ip_address(host)
        indicators.append(("ip_url", "high", "URL uses an IP address instead of a domain", url))
    except ValueError:
        pass

    if host in SHORTENERS or host.startswith("www.") and host[4:] in SHORTENERS:
        indicators.append(("url_shortener", "medium", "URL uses a shortening service that hides the destination", url))

    if parsed.scheme == "http":
        indicators.append(("plain_http", "low", "URL uses plain HTTP, not HTTPS", url))

    if "@" in url:
        indicators.append(("url_with_at", "high", "URL contains '@', often used to hide the real host", url))

    is_ip = False
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        pass
    if not is_ip and host.count(".") >= 3:
        indicators.append(("many_subdomains", "medium", "URL has many subdomains", url))

    if len(url) > 150:
        indicators.append(("long_url", "low", "URL is unusually long", url[:200]))

    if host.startswith("xn--") or ".xn--" in host:
        indicators.append(("punycode_domain", "high", "Domain uses punycode, often for look-alike domains", url))

    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    if tld in SUSPICIOUS_TLDS:
        indicators.append(("suspicious_tld", "low", f"Domain uses a TLD often abused in phishing: .{tld}", url))

    if re.search(r"(login|verify|secure|update|confirm|account|bank)[-.]?(login|verify|secure|update)", host):
        indicators.append(("suspicious_domain_words", "medium", "Domain contains login/verify-style words", url))

    return indicators


def check_reputation(url: str) -> dict:
    """Threat-intelligence reputation, best-effort only.

    Returns {"service": ..., "verdict": "unknown"|"malicious"|"clean",
    "detail": ...}. With no API key configured the verdict is always
    "unknown" — the system never invents a reputation.
    """
    if not settings.virustotal_api_key:
        return {"service": "virustotal", "verdict": "unknown",
                "detail": "No VirusTotal API key configured"}
    try:
        resp = httpx.get(
            "https://www.virustotal.com/api/v3/urls",
            headers={"x-apikey": settings.virustotal_api_key},
            timeout=10,
        )
        # A real lookup needs the URL id (base64url of the URL); this
        # Phase 1 call only verifies the key/service is reachable.
        # Full reputation lookup is Phase 2 threat-intel work.
        if resp.status_code in (200, 401, 403):
            return {"service": "virustotal", "verdict": "unknown",
                    "detail": f"Reputation lookup not implemented in Phase 1 (HTTP {resp.status_code})"}
        return {"service": "virustotal", "verdict": "unknown",
                "detail": f"VirusTotal returned HTTP {resp.status_code}"}
    except Exception as exc:  # network down, timeout, etc.
        return {"service": "virustotal", "verdict": "unknown", "detail": str(exc)}


def analyze_urls_in_text(text: str) -> AnalysisResult:
    result = AnalysisResult(content_type="url", extracted_text=text or "")
    urls = extract_urls(text)
    result.metadata["urls"] = urls
    for url in urls:
        for code, severity, description, evidence in analyze_url(url):
            result.add(code, severity, description, evidence)
    result.metadata["reputation"] = [check_reputation(u) for u in urls[:3]]
    result.status = "ok"
    return result
