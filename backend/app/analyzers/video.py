"""Video analysis — format validation, metadata, frame OCR.

Frames are extracted at a configurable interval (default: every
5 seconds, at most 10 frames) and OCR is run on them when Tesseract
is available. If OpenCV or Tesseract is missing, that part is
reported as unavailable — never faked.
"""

import shutil

from ..config import settings
from .schemas import AnalysisResult
from .text import analyze_text
from .urls import analyze_urls_in_text


def analyze_video(path: str, filename: str = "video.mp4") -> AnalysisResult:
    result = AnalysisResult(content_type="video")
    try:
        import cv2
    except ImportError:
        result.status = "unavailable"
        result.errors.append("OpenCV is not installed")
        return result

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        result.status = "failed"
        result.errors.append("Invalid or unreadable video file")
        return result

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = frames_total / fps if fps else 0
        result.metadata = {
            "fps": round(fps, 2),
            "frames": frames_total,
            "duration_seconds": round(duration, 2),
            "resolution": [width, height],
        }

        interval = max(1, settings.frame_interval_seconds)
        max_frames = settings.max_video_frames
        ocr_texts: list[str] = []
        ocr_available = shutil.which("tesseract") is not None
        if not ocr_available:
            result.errors.append("Frame OCR unavailable: tesseract binary not found")
            result.status = "partial"

        if ocr_available:
            try:
                import pytesseract
                from PIL import Image

                step = max(1, int(fps * interval)) if fps else 30
                taken = 0
                idx = 0
                while taken < max_frames:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    try:
                        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                        ocr_texts.append(pytesseract.image_to_string(img) or "")
                    except Exception as exc:
                        result.errors.append(f"Frame OCR failed: {exc}")
                        break
                    taken += 1
                    idx += step
            except Exception as exc:
                result.errors.append(f"Frame extraction failed: {exc}")
                result.status = "partial"

        full_text = "\n".join(t for t in ocr_texts if t.strip())
        result.extracted_text = full_text
        result.metadata["frames_ocr"] = len([t for t in ocr_texts if t.strip()])
        for sub in (analyze_text(full_text, "video"), analyze_urls_in_text(full_text)):
            result.indicators.extend(sub.indicators)
        if result.status != "partial":
            result.status = "ok"
    finally:
        cap.release()
    return result
