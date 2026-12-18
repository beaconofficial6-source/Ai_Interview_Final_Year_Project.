from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.ollama_service import (
    ALLOWED_IMAGE_EXTENSIONS,
    check_ollama_health,
    generate_questions_with_ollama,
    validate_and_prepare_document,
    validate_and_prepare_image,
)
from app.schemas import AiGenerateResponse, HealthResponse

app = FastAPI(
    title="AI Question Generator - FastAPI Ollama + MCP RAG Service",
    version="1.0.0",
    description="Processes topics, research papers, and live web search via Tavily MCP + Ollama RAG.",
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
    reachable, model_available = check_ollama_health(settings)
    return HealthResponse(
        status="UP",
        service="fastapi-ai-service",
        provider="ollama",
        model=settings.ollama_model,
        embedModel=settings.ollama_embed_model,
        ollamaReachable=reachable,
        modelAvailable=model_available,
        tavilyConfigured=settings.is_tavily_configured,
        maxFileSizeMb=settings.max_file_size_mb,
    )


async def _read_bounded(upload: UploadFile, max_bytes: int, max_mb: int) -> bytes:
    raw = await upload.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file '{upload.filename}' exceeds the {max_mb} MB size limit.",
        )
    return raw


@app.post("/api/ai/generate-questions", response_model=AiGenerateResponse)
async def generate_questions(
    system_prompt: str = Form(...),
    user_prompt: str = Form(...),
    question_count: int = Form(..., ge=1, le=50),
    input_type: str = Form("TOPIC"),
    file: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),
) -> AiGenerateResponse:
    settings = get_settings()

    if not system_prompt.strip() or not user_prompt.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both system_prompt and user_prompt are required.",
        )

    image_base64 = None
    extracted_text = None
    document_name = "Uploaded Document"

    if file is not None and file.filename:
        raw_bytes = await _read_bounded(
            file, settings.max_file_size_bytes, settings.max_file_size_mb
        )
        ext = Path(file.filename).suffix.lower()
        if image is None and ext in ALLOWED_IMAGE_EXTENSIONS:
            image_base64 = validate_and_prepare_image(
                filename=file.filename,
                file_bytes=raw_bytes,
                max_size_bytes=settings.max_file_size_bytes,
                max_size_mb=settings.max_file_size_mb,
            )
        else:
            document_name, extracted_text = validate_and_prepare_document(
                filename=file.filename,
                file_bytes=raw_bytes,
                max_size_bytes=settings.max_file_size_bytes,
                max_size_mb=settings.max_file_size_mb,
            )

    if image is not None and image.filename:
        img_bytes = await _read_bounded(
            image, settings.max_file_size_bytes, settings.max_file_size_mb
        )
        image_base64 = validate_and_prepare_image(
            filename=image.filename,
            file_bytes=img_bytes,
            max_size_bytes=settings.max_file_size_bytes,
            max_size_mb=settings.max_file_size_mb,
        )

    return generate_questions_with_ollama(
        settings=settings,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        question_count=question_count,
        image_base64=image_base64,
        extracted_text=extracted_text,
        document_name=document_name,
    )


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host="0.0.0.0", port=cfg.ai_service_port, reload=True)
