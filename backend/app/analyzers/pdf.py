"""PDF analysis — metadata, text, embedded URLs, suspicious structures.

Never executes embedded scripts or attachments. Suspicious PDF
structures are only *reported* (e.g. /JavaScript, /Launch).
"""

import re

from .schemas import AnalysisResult
from .text import analyze_text
from .urls import analyze_url, analyze_urls_in_text, extract_urls

SUSPICIOUS_PDF_MARKERS = {
    "/JavaScript": "PDF contains JavaScript",
    "/JS": "PDF contains JavaScript (/JS)",
    "/Launch": "PDF contains a Launch action",
    "/EmbeddedFile": "PDF contains an embedded file",
    "/OpenAction": "PDF contains an OpenAction (runs on open)",
    "/AA": "PDF contains additional actions (/AA)",
}


def analyze_pdf(data: bytes, filename: str = "document.pdf") -> AnalysisResult:
    result = AnalysisResult(content_type="pdf")
    try:
        import fitz  # PyMuPDF
    except ImportError:
        result.status = "unavailable"
        result.errors.append("PyMuPDF is not installed")
        return result

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        result.status = "failed"
        result.errors.append(f"Invalid or unreadable PDF: {exc}")
        return result

    with doc:
        result.metadata = {
            "pages": len(doc),
            "metadata": {k: str(v) for k, v in (doc.metadata or {}).items() if v},
        }
        texts: list[str] = []
        link_urls: list[str] = []
        for page in doc:
            texts.append(page.get_text() or "")
            for link in page.get_links():
                uri = link.get("uri")
                if uri:
                    link_urls.append(uri)
        full_text = "\n".join(texts)
        result.extracted_text = full_text
        urls = sorted(set(extract_urls(full_text) + link_urls))
        result.metadata["urls"] = urls

        # Suspicious structures — raw-byte markers, read-only.
        raw = data[:200_000]
        for marker, description in SUSPICIOUS_PDF_MARKERS.items():
            if marker.encode() in raw:
                result.add("suspicious_pdf_structure", "high", description, marker)

        for sub in (analyze_text(full_text, "pdf"), analyze_urls_in_text(full_text)):
            result.indicators.extend(sub.indicators)
        for url in urls:
            for code, severity, description, evidence in analyze_url(url):
                result.add(code, severity, description, evidence)
    result.status = "ok"
    return result
