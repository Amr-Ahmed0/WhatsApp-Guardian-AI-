"""Image analysis — format validation, metadata, OCR.

OCR needs the `tesseract` binary. If it is missing, OCR is reported
as unavailable — the image is still validated and its metadata is
returned, but no text is invented.
"""

import io
import shutil

from .schemas import AnalysisResult
from .text import analyze_text
from .urls import analyze_urls_in_text


def analyze_image(data: bytes, filename: str = "image") -> AnalysisResult:
    result = AnalysisResult(content_type="image")
    try:
        from PIL import Image
    except ImportError:
        result.status = "unavailable"
        result.errors.append("Pillow is not installed")
        return result

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            result.metadata = {
                "format": img.format,
                "size": list(img.size),
                "mode": img.mode,
            }
            ocr_text = ""
            if shutil.which("tesseract"):
                try:
                    import pytesseract

                    ocr_text = pytesseract.image_to_string(img) or ""
                except Exception as exc:
                    result.errors.append(f"OCR failed: {exc}")
            else:
                result.errors.append("OCR unavailable: tesseract binary not found")
                result.status = "partial"
            result.extracted_text = ocr_text.strip()
            if ocr_text.strip():
                for sub in (analyze_text(ocr_text, "image"), analyze_urls_in_text(ocr_text)):
                    result.indicators.extend(sub.indicators)
            if result.status != "partial":
                result.status = "ok"
    except Exception as exc:
        result.status = "failed"
        result.errors.append(f"Invalid or unreadable image: {exc}")
    return result
