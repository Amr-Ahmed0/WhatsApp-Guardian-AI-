"""Orchestrator — one entry point for text messages and files."""

import os

from .documents import analyze_docx, analyze_txt, analyze_xlsx
from .files import detect_kind, validate_upload, write_temp
from .images import analyze_image
from .pdf import analyze_pdf
from .schemas import AnalysisResult
from .text import analyze_text
from .urls import analyze_urls_in_text
from .video import analyze_video


def analyze_text_message(text: str) -> AnalysisResult:
    """Analyze a plain text message: text patterns + URLs inside it."""
    text_result = analyze_text(text, "text")
    url_result = analyze_urls_in_text(text)
    merged = AnalysisResult(
        content_type="text",
        extracted_text=text or "",
        indicators=text_result.indicators + url_result.indicators,
        status="ok",
        metadata={"urls": url_result.metadata.get("urls", []),
                  "reputation": url_result.metadata.get("reputation", [])},
    )
    return merged


def analyze_file(data: bytes, filename: str) -> AnalysisResult:
    """Validate, then route to the right analyzer by detected kind."""
    ok, kind, _mime, error = validate_upload(data, filename)
    if not ok:
        return AnalysisResult(content_type="unknown", status="failed", errors=[error])

    if kind == "image":
        return analyze_image(data, filename)
    if kind == "pdf":
        return analyze_pdf(data, filename)
    if kind == "text":
        return analyze_txt(data)

    if kind == "document":
        suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        if suffix == "docx":
            return analyze_docx(data)
        if suffix == "xlsx":
            return analyze_xlsx(data)
        return AnalysisResult(content_type="document", status="failed",
                              errors=["Unsupported document type"])

    if kind == "video":
        path = write_temp(data, filename)
        try:
            return analyze_video(path, filename)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    return AnalysisResult(content_type="unknown", status="failed",
                          errors=[f"Unsupported content kind: {kind}"])
