"""Phase 1 API — POST /analyse (text JSON) and /analyse/file (upload).

Both return the standardized AnalysisResult. No verdict, no risk
score — those are Phase 2. Unknown / failed content is never
reported as safe.
"""

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from .analyzers import analyze_file, analyze_text_message
from .analyzers.schemas import AnalysisResult

router = APIRouter()


class TextMessage(BaseModel):
    message_id: str = ""
    sender: str = ""
    text: str = ""
    source: str = "simulator"


@router.post("/analyse", response_model=AnalysisResult)
def analyse_text_message(payload: TextMessage):
    if not payload.text:
        raise HTTPException(status_code=400, detail="text is required")
    return analyze_text_message(payload.text)


@router.post("/analyse/file", response_model=AnalysisResult)
async def analyse_file_upload(file: UploadFile = File(...)):
    data = await file.read()
    result = analyze_file(data, file.filename or "upload")
    if result.status == "failed" and result.errors:
        # Rejected files (too large, unsupported) are client errors,
        # but the standardized result is still returned in the detail.
        raise HTTPException(status_code=400, detail=result.errors[0])
    return result
