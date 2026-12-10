"""Phase 1 tests — analyzers, using safe samples generated in-code.

No real phishing material, no malware, no external network.
OCR tests accept that Tesseract may be absent locally: then the
analyzer must report "partial" + an error, never invented text.
"""

import io
import os
import shutil

os.environ["DATABASE_URL"] = "sqlite:///./test_guardian.db"

from app.analyzers.engine import analyze_file, analyze_text_message
from app.analyzers.files import detect_kind, safe_filename, validate_upload
from app.analyzers.text import analyze_text
from app.analyzers.urls import analyze_url, extract_urls

PHISHING_TEXT = (
    "Hello, this is your bank support team. Your account will be closed "
    "today. Pay now and send your password and verification code urgently. "
    "Click the link http://192.168.1.10/login-verify to confirm."
)
SAFE_TEXT = "Hi, can we meet tomorrow at 10am to review the project plan? Thanks!"


def codes(result):
    return {i.code for i in result.indicators}


# --- Text ---

def test_phishing_text_finds_indicators():
    r = analyze_text_message(PHISHING_TEXT)
    assert r.status == "ok"
    found = codes(r)
    assert "urgent_payment" in found
    assert "credential_request" in found
    assert "account_threat" in found
    assert "ip_url" in found


def test_safe_text_finds_no_high_indicators():
    r = analyze_text_message(SAFE_TEXT)
    assert r.status == "ok"
    assert not ({i.code for i in r.indicators if i.severity == "high"})


def test_empty_text_is_ok():
    assert analyze_text("").status == "ok"


# --- URLs ---

def test_extract_urls():
    assert extract_urls("see https://example.com/a and www.test.org/b") == [
        "https://example.com/a",
        "www.test.org/b",
    ]


def test_url_indicators():
    ip_codes = {c for c, _, _, _ in analyze_url("http://192.168.0.5/login")}
    assert "ip_url" in ip_codes
    assert "many_subdomains" not in ip_codes  # an IP is not subdomains
    assert "url_shortener" in {c for c, _, _, _ in analyze_url("https://bit.ly/abc123")}
    assert "plain_http" in {c for c, _, _, _ in analyze_url("http://example.com")}
    safe = analyze_url("https://example.com/about")
    assert safe == [] or all(c in ("suspicious_tld",) for c, _, _, _ in safe)


# --- File validation ---

def test_safe_filename_blocks_traversal():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert "/" not in safe_filename("a/b/c.txt")


def test_validate_rejects_unknown_and_empty():
    assert validate_upload(b"", "x.txt")[0] is False
    assert validate_upload(b"\x00\x01\x02\x03", "x.bin")[0] is False


def test_detect_kind_png_and_pdf():
    assert detect_kind(b"\x89PNG\r\n\x1a\n" + b"\x00" * 10, "a.png")[0] == "image"
    assert detect_kind(b"%PDF-1.7\n", "a.pdf")[0] == "pdf"


# --- Documents (generated in-code) ---

def test_txt_with_suspicious_url():
    data = b"Please pay now at https://bit.ly/abc - send your OTP"
    r = analyze_file(data, "note.txt")
    assert r.status == "ok"
    assert "urgent_payment" in codes(r)
    assert "url_shortener" in codes(r)


def test_docx_extraction():
    import docx

    buf = io.BytesIO()
    doc = docx.Document()
    doc.add_paragraph("Your account will be closed, send your password now.")
    doc.save(buf)
    r = analyze_file(buf.getvalue(), "note.docx")
    assert r.status == "ok"
    assert "credential_request" in codes(r)
    assert "password" in r.extracted_text.lower()


def test_xlsx_extraction():
    import openpyxl

    buf = io.BytesIO()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Pay now at http://10.0.0.1/pay"
    wb.save(buf)
    r = analyze_file(buf.getvalue(), "sheet.xlsx")
    assert r.status == "ok"
    assert "ip_url" in codes(r)


def test_pdf_extraction_and_links():
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Verify your account now: https://example.com/verify")
    buf = io.BytesIO()
    doc.save(buf)
    r = analyze_file(buf.getvalue(), "doc.pdf")
    assert r.status == "ok"
    assert r.metadata["pages"] == 1
    assert "verify" in r.extracted_text.lower()
    assert "https://example.com/verify" in r.metadata["urls"]


def test_pdf_with_javascript_marker_is_flagged_not_executed():
    # A minimal PDF whose raw bytes contain /JavaScript — the analyzer
    # must only report it, never run it.
    import fitz

    doc = fitz.open()
    doc.new_page()
    buf = io.BytesIO()
    doc.save(buf)
    data = buf.getvalue() + b"\n% /JavaScript marker for test\n"
    # Note: appending after EOF keeps the file readable by fitz in most
    # cases; if fitz rejects it, the analyzer must fail honestly.
    r = analyze_file(data, "doc.pdf")
    assert r.status in ("ok", "failed")
    if r.status == "ok":
        assert "suspicious_pdf_structure" in codes(r)


# --- Images ---

def test_image_metadata_and_ocr_honesty():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (200, 60), "white").save(buf, format="PNG")
    r = analyze_file(buf.getvalue(), "img.png")
    assert r.metadata["format"] == "PNG"
    if shutil.which("tesseract"):
        assert r.status in ("ok", "partial")
    else:
        # No tesseract locally: must say so, not invent OCR text.
        assert r.status == "partial"
        assert r.extracted_text == ""
        assert any("tesseract" in e for e in r.errors)


def test_corrupt_image_fails_honestly():
    r = analyze_file(b"\x89PNG\r\n\x1a\n" + b"not an image", "img.png")
    assert r.status == "failed"
    assert r.errors


# --- Video ---

def test_invalid_video_fails_honestly():
    r = analyze_file(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 100, "clip.mp4")
    assert r.status in ("failed", "unavailable", "partial")
    # Never claim a successful analysis of a file it could not read.
    if r.status == "ok":
        assert r.metadata.get("frames", 0) > 0
