import base64
import io
import json
from pathlib import Path
from typing import Optional

import httpx
from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from app.config import Settings
from app.schemas import AiGenerateResponse

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".md", ".csv"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def validate_and_prepare_file(
    filename: str,
    file_bytes: bytes,
    max_size_bytes: int,
    max_size_mb: int,
) -> tuple[Optional[str], Optional[str]]:
    """
    Validates file size and extension/content, returning either:
    - (base64_image_str, None) for images
    - (None, extracted_text) for PDF/text/markdown/csv documents
    """
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(file_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file exceeds the {max_size_mb} MB size limit.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS and ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_DOCUMENT_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext or 'unknown'}'. Allowed: {allowed}.",
        )

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            with Image.open(io.BytesIO(file_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, Exception) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image is corrupted or not a valid image file.",
            ) from exc
        return base64.b64encode(file_bytes).decode("ascii"), None

    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if len(reader.pages) == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded PDF has no pages.",
                )
            snippets = []
            for page in reader.pages[:25]:
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    snippets.append(page_text)
            extracted_text = "\n\n".join(snippets)[:28000].strip()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF could not be read or is corrupted.",
            ) from exc

        if not extracted_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No selectable text could be extracted from this PDF. "
                    "Please upload a text-based PDF, a TXT/MD document, or enter a topic name."
                ),
            )

        return None, f"[Uploaded PDF ({filename}) Extracted Content]:\n{extracted_text}"

    # Plain text / Markdown / CSV
    text_content = file_bytes.decode("utf-8", errors="replace").strip()
    if not text_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded text document contains no readable content.",
        )
    return None, f"[Uploaded Document ({filename}) Content]:\n{text_content[:28000]}"


def check_ollama_health(settings: Settings) -> tuple[bool, bool]:
    """Returns (ollama_reachable, configured_model_available)."""
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(f"{settings.ollama_base_url}/api/tags")
            if resp.status_code != 200:
                return False, False
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            target = settings.ollama_model
            available = any(
                m == target or m.split(":")[0] == target.split(":")[0] and m == target
                for m in models
            )
            if not available and ":" not in target:
                available = any(m == f"{target}:latest" for m in models)
            return True, available
    except Exception:
        return False, False


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        first_nl = cleaned.find("\n")
        if first_nl >= 0:
            cleaned = cleaned[first_nl + 1 :]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    return cleaned.strip()


def generate_questions_with_ollama(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    question_count: int,
    image_base64: Optional[str] = None,
    extracted_text: Optional[str] = None,
) -> AiGenerateResponse:
    target_model = settings.ollama_model

    if image_base64 is not None:
        if not settings.ollama_vision_model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"The active Ollama model '{settings.ollama_model}' is text-only and cannot process photos. "
                    "Please use Topic Name or a PDF/text file, or pull a vision model (e.g. 'ollama pull qwen2.5vl:7b') "
                    "and set OLLAMA_VISION_MODEL in .env."
                ),
            )
        target_model = settings.ollama_vision_model

    combined_prompt = user_prompt.strip()
    if extracted_text:
        combined_prompt = f"{combined_prompt}\n\n{extracted_text}"

    user_message: dict = {
        "role": "user",
        "content": combined_prompt,
    }
    if image_base64 is not None:
        user_message["images"] = [image_base64]

    payload = {
        "model": target_model,
        "stream": False,
        "format": AiGenerateResponse.model_json_schema(),
        "options": {
            "temperature": 0.6,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            user_message,
        ],
    }

    try:
        with httpx.Client(timeout=180.0) as client:
            resp = client.post(f"{settings.ollama_base_url}/api/chat", json=payload)
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Ollama is unreachable at {settings.ollama_base_url}. "
                f"Ensure Ollama is running and model '{target_model}' is available."
            ),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to communicate with Ollama: {str(exc)}",
        ) from exc

    if resp.status_code >= 400:
        err_msg = resp.text
        try:
            err_json = resp.json()
            if isinstance(err_json, dict) and "error" in err_json:
                err_msg = str(err_json["error"])
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Ollama error: {err_msg}",
        )

    try:
        body = resp.json()
        raw_content = body.get("message", {}).get("content", "")
        if not raw_content:
            raise ValueError("Empty content in Ollama response.")
        parsed = AiGenerateResponse.model_validate(json.loads(_strip_code_fences(raw_content)))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Ollama returned an unexpected JSON structure: {str(exc)}",
        ) from exc

    if not parsed.questions:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Ollama did not return any generated questions.",
        )

    trimmed_questions = parsed.questions[:question_count]
    for idx, q in enumerate(trimmed_questions, start=1):
        q.questionNumber = idx

    return AiGenerateResponse(
        detectedTopic=parsed.detectedTopic,
        summary=parsed.summary,
        questions=trimmed_questions,
    )
