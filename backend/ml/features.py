"""URL numeric features — shared by training and inference,
so the model always sees the same features in the same order."""

import ipaddress
import re
from urllib.parse import urlparse

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
              "buff.ly", "rebrand.ly", "cutt.ly", "shorte.st", "adf.ly"}
SUSPICIOUS_TLDS = {"xyz", "top", "club", "online", "site", "buzz", "tk", "ml", "ga"}

FEATURE_NAMES = [
    "url_length", "host_length", "num_dots", "num_subdomains",
    "has_ip", "is_http", "is_shortener", "has_at",
    "num_digits", "num_hyphens", "login_word", "suspicious_tld",
]


def url_features(url: str) -> list[float]:
    parsed = urlparse(url if "://" in url else f"http://{url}")
    host = (parsed.hostname or "").lower()
    try:
        ipaddress.ip_address(host)
        has_ip = 1.0
    except ValueError:
        has_ip = 0.0
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    return [
        float(len(url)),
        float(len(host)),
        float(host.count(".")),
        float(max(0, host.count(".") - 1)) if not has_ip else 0.0,
        has_ip,
        1.0 if parsed.scheme == "http" else 0.0,
        1.0 if host in SHORTENERS or host[4:] in SHORTENERS else 0.0,
        1.0 if "@" in url else 0.0,
        float(sum(c.isdigit() for c in url)),
        float(url.count("-")),
        1.0 if re.search(r"login|verify|secure|account|bank|update", host) else 0.0,
        1.0 if tld in SUSPICIOUS_TLDS else 0.0,
    ]
