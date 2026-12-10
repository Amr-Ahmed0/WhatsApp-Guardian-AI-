"""Other documents — TXT, DOCX, XLSX. Safe, read-only extraction."""

from .schemas import AnalysisResult
from .text import analyze_text
from .urls import analyze_urls_in_text


def analyze_txt(data: bytes) -> AnalysisResult:
    result = AnalysisResult(content_type="text")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
        result.errors.append("File was not valid UTF-8; invalid bytes were replaced")
        result.status = "partial"
    result.extracted_text = text
    for sub in (analyze_text(text, "text"), analyze_urls_in_text(text)):
        result.indicators.extend(sub.indicators)
    if result.status != "partial":
        result.status = "ok"
    return result


def analyze_docx(data: bytes) -> AnalysisResult:
    result = AnalysisResult(content_type="document")
    try:
        import io

        import docx
    except ImportError:
        result.status = "unavailable"
        result.errors.append("python-docx is not installed")
        return result
    try:
        doc = docx.Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        text = "\n".join(p for p in parts if p)
    except Exception as exc:
        result.status = "failed"
        result.errors.append(f"Invalid or unreadable DOCX: {exc}")
        return result
    result.extracted_text = text
    for sub in (analyze_text(text, "document"), analyze_urls_in_text(text)):
        result.indicators.extend(sub.indicators)
    result.status = "ok"
    return result


def analyze_xlsx(data: bytes) -> AnalysisResult:
    result = AnalysisResult(content_type="document")
    try:
        import io

        import openpyxl
    except ImportError:
        result.status = "unavailable"
        result.errors.append("openpyxl is not installed")
        return result
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        cells: list[str] = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for value in row:
                    if value is not None:
                        cells.append(str(value))
        text = "\n".join(cells)
    except Exception as exc:
        result.status = "failed"
        result.errors.append(f"Invalid or unreadable XLSX: {exc}")
        return result
    result.extracted_text = text
    for sub in (analyze_text(text, "document"), analyze_urls_in_text(text)):
        result.indicators.extend(sub.indicators)
    result.status = "ok"
    return result
