"""File validation — size, MIME type, magic bytes, safe names.

Never trust a filename or a Content-Type header alone. The magic
bytes (file signature) decide what a file really is.
"""

import os
import re
from pathlib import Path

from ..config import settings

# magic bytes -> (kind, mime)
SIGNATURES: list[tuple[bytes, str, str]] = [
    (b"\x89PNG\r\n\x1a\n", "image", "image/png"),
    (b"\xff\xd8\xff", "image", "image/jpeg"),
    (b"GIF87a", "image", "image/gif"),
    (b"GIF89a", "image", "image/gif"),
    (b"RIFF", "image", "image/webp"),  # + WEBP at offset 8, checked below
    (b"%PDF-", "pdf", "application/pdf"),
    (b"PK\x03\x04", "office", "application/zip"),  # docx/xlsx are ZIPs
]

ALLOWED_KINDS = {"image", "pdf", "video", "document", "text"}

# extension -> (kind, mime)
EXTENSIONS = {
    ".png": ("image", "image/png"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".gif": ("image", "image/gif"),
    ".webp": ("image", "image/webp"),
    ".pdf": ("pdf", "application/pdf"),
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".webm": ("video", "video/webm"),
    ".txt": ("text", "text/plain"),
    ".docx": ("document", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".xlsx": ("document", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}

VIDEO_SIGNATURES = (b"\x00\x00\x00\x18ftyp", b"\x00\x00\x00\x20ftyp")


def safe_filename(name: str) -> str:
    """Strip directories and unsafe characters — prevents path traversal."""
    name = Path(name or "upload").name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name[:100] or "upload"


def detect_kind(data: bytes, filename: str) -> tuple[str, str]:
    """Return (kind, mime) from magic bytes, falling back to extension
    for plain text (which has no signature). Unknown -> ('unknown', '')."""
    if data.startswith(b"\x89PNG"):
        return "image", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image", "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image", "image/webp"
    if data.startswith(b"%PDF-"):
        return "pdf", "application/pdf"
    if data.startswith(b"PK\x03\x04"):
        ext = Path(filename).suffix.lower()
        if ext in EXTENSIONS:
            return EXTENSIONS[ext]
        return "office", "application/zip"
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return "video", "video/mp4"
    ext = Path(filename).suffix.lower()
    if ext == ".txt":
        try:
            data.decode("utf-8")
            return "text", "text/plain"
        except UnicodeDecodeError:
            return "unknown", ""
    if ext in EXTENSIONS:
        # Extension alone is weak evidence; only accept it for text,
        # everything else must have matched a signature above.
        return "unknown", ""
    return "unknown", ""


def validate_upload(data: bytes, filename: str) -> tuple[bool, str, str, str]:
    """Return (ok, kind, mime, error). ok=False means reject the file."""
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        return False, "", "", f"File too large: {len(data)} bytes > {max_bytes} bytes limit"
    if not data:
        return False, "", "", "Empty file"
    kind, mime = detect_kind(data, filename)
    if kind == "unknown":
        return False, "", "", "Unsupported or unrecognized file type"
    if kind == "office":
        return False, "", "", "ZIP/Office file type could not be confirmed from its extension"
    return True, kind, mime, ""


def write_temp(data: bytes, filename: str) -> str:
    """Write to a safe temp file inside the configured temp dir.
    Returns the absolute path. Caller must delete it after use."""
    import tempfile

    tmpdir = Path(settings.temp_dir)
    tmpdir.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="guardian-", suffix="-" + safe_filename(filename), dir=str(tmpdir))
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path
