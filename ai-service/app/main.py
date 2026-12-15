from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.gemini_service import (
    generate_questions_with_gemini,
    validate_and_prepare_file_part,
)
from app.schemas import AiGenerateResponse, HealthResponse

app = FastAPI(
    title="AI Question Generator - FastAPI AI Service",
    version="1.0.0",
    description="Processes topic, PDF/documents, and images using Google Gemini.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/ai/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="UP",
        service="fastapi-ai-service",
        model=settings.gemini_model,
        apiKeyConfigured=settings.is_api_key_configured,
        maxFileSizeMb=settings.max_file_size_mb,
    )


@app.post("/api/ai/generate-questions", response_model=AiGenerateResponse)
async def generate_questions(
    system_prompt: str = Form(...),
    user_prompt: str = Form(...),
    question_count: int = Form(..., ge=1, le=50),
    input_type: str = Form("TOPIC"),
    file: Optional[UploadFile] = File(None),
) -> AiGenerateResponse:
    settings = get_settings()

    if not system_prompt.strip() or not user_prompt.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both system_prompt and user_prompt are required.",
        )

    file_part = None
    extracted_text = None

    if file is not None and file.filename:
        # Read up to max_file_size_bytes + 1 to enforce size limit before loading unbounded memory
        raw_bytes = await file.read(settings.max_file_size_bytes + 1)
        if len(raw_bytes) > settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded file exceeds the {settings.max_file_size_mb} MB size limit.",
            )
        file_part, extracted_text = validate_and_prepare_file_part(
            filename=file.filename,
            content_type=file.content_type,
            file_bytes=raw_bytes,
            max_size_bytes=settings.max_file_size_bytes,
            max_size_mb=settings.max_file_size_mb,
        )

    return generate_questions_with_gemini(
        settings=settings,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        question_count=question_count,
        file_part=file_part,
        extracted_text=extracted_text,
    )


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host="0.0.0.0", port=cfg.ai_service_port, reload=True)
