import io
import json
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, status
from google import genai
from google.genai import types
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from app.config import Settings
from app.schemas import AiGenerateResponse

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".md", ".csv"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

EXTENSION_TO_MIME = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def validate_and_prepare_file_part(
    filename: str,
    content_type: Optional[str],
    file_bytes: bytes,
    max_size_bytes: int,
    max_size_mb: int,
) -> tuple[Optional[types.Part], Optional[str]]:
    """
    Validates file size and extension/content, returning either a Gemini Part
    (for PDF or images) or extracted UTF-8 text (for text/markdown/csv files).
    """
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(file_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded file exceeds the {max_size_mb} MB size limit.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS and ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_DOCUMENT_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext or 'unknown'}'. Allowed: {allowed}.",
        )

    resolved_mime = EXTENSION_TO_MIME.get(ext) or (content_type or "application/octet-stream")

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            with Image.open(io.BytesIO(file_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, Exception) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image is corrupted or not a valid image file.",
            ) from exc
        return types.Part.from_bytes(data=file_bytes, mime_type=resolved_mime), None

    if ext == ".pdf":
        extracted_text = ""
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if len(reader.pages) == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded PDF has no pages.",
                )
            snippets = []
            for page in reader.pages[:15]:
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    snippets.append(page_text)
            extracted_text = "\n\n".join(snippets)[:20000]
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF could not be read or is corrupted.",
            ) from exc

        pdf_part = types.Part.from_bytes(data=file_bytes, mime_type="application/pdf")
        note = f"[PDF attached: {filename}. Extracted text preview:\n{extracted_text}]" if extracted_text else f"[PDF attached: {filename}]"
        return pdf_part, note

    # Plain text / Markdown / CSV
    text_content = file_bytes.decode("utf-8", errors="replace").strip()
    if not text_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded text document contains no readable content.",
        )
    return None, f"[Uploaded Document ({filename}) Content]:\n{text_content[:30000]}"


def generate_questions_with_gemini(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    question_count: int,
    file_part: Optional[types.Part] = None,
    extracted_text: Optional[str] = None,
) -> AiGenerateResponse:
    if not settings.is_api_key_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "GEMINI_API_KEY is not configured. Please add your Gemini API key "
                "to the .env file and restart the AI service."
            ),
        )

    combined_prompt = user_prompt.strip()
    if extracted_text:
        combined_prompt = f"{combined_prompt}\n\n{extracted_text}"

    contents: list = []
    if file_part is not None:
        contents.append(file_part)
    contents.append(combined_prompt)

    client = genai.Client(api_key=settings.gemini_api_key)

    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.6,
                response_mime_type="application/json",
                response_schema=AiGenerateResponse,
            ),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini API call failed: {str(exc)}",
        ) from exc

    parsed: Optional[AiGenerateResponse] = None
    if getattr(response, "parsed", None) is not None:
        parsed = response.parsed
    elif getattr(response, "text", None):
        try:
            payload = json.loads(response.text)
            parsed = AiGenerateResponse.model_validate(payload)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Gemini returned an unexpected response format: {str(exc)}",
            ) from exc

    if parsed is None or not parsed.questions:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini did not return any generated questions.",
        )

    # Normalize sequential 1-based numbering and trim if model returned extra
    trimmed_questions = parsed.questions[:question_count]
    for idx, q in enumerate(trimmed_questions, start=1):
        q.questionNumber = idx

    return AiGenerateResponse(
        detectedTopic=parsed.detectedTopic,
        summary=parsed.summary,
        questions=trimmed_questions,
    )
