import base64
from datetime import datetime
import io
import json
import re
from pathlib import Path
from typing import Optional

import httpx
from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from app.config import Settings
from app.mcp_client import call_tavily_mcp_search, list_mcp_tools_for_ollama
from app.rag_pipeline import (
    RagChunk,
    build_chunks_from_tavily,
    chunk_text,
    format_rag_context,
    retrieve_relevant_chunks,
)
from app.schemas import AiGenerateResponse, RagSourceItem

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".md", ".csv"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

MAX_PDF_PAGES = 50
MAX_EXTRACTED_CHARS = 60000

_MONTH_NAMES = (
    r"January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
_DATE_PATTERNS = [
    re.compile(rf"\b\d{{1,2}}\s+(?:{_MONTH_NAMES})\.?,?\s+\d{{4}}\b", re.IGNORECASE),
    re.compile(rf"\b(?:{_MONTH_NAMES})\.?\s+\d{{1,2}},?\s+\d{{4}}\b", re.IGNORECASE),
    re.compile(rf"\b(?:{_MONTH_NAMES})\.?\s+\d{{4}}\b", re.IGNORECASE),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b"),
    re.compile(r"\barXiv:\d{4}\.\d{4,5}(?:v\d+)?\b", re.IGNORECASE),
]
_RECENCY_PATTERN = re.compile(
    r"\b(202[5-9]|203\d|latest|current|currently|today|yesterday|recent|recently|"
    r"this year|this month|this week|now|news|breaking|newly released|up-to-date)\b",
    re.IGNORECASE,
)


def _format_pdf_date(raw_value: Optional[str]) -> Optional[str]:
    if not raw_value:
        return None
    text = str(raw_value).strip()
    match = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", text)
    if not match:
        return text
    year, month, day, hour, minute, second = match.groups()
    date_part = year
    if month:
        date_part += f"-{month}"
        if day:
            date_part += f"-{day}"
    if hour and minute:
        date_part += f" {hour}:{minute}"
        if second:
            date_part += f":{second}"
    return date_part


def _clean_extracted_text(text: str) -> str:
    cleaned = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _extract_date_candidates(text: str, limit: int = 12) -> list[str]:
    seen: list[str] = []
    for pattern in _DATE_PATTERNS:
        for match in pattern.findall(text):
            candidate = re.sub(r"\s+", " ", match).strip()
            if candidate and candidate not in seen:
                seen.append(candidate)
                if len(seen) >= limit:
                    return seen
    return seen


def _extract_pdf_metadata_lines(reader: PdfReader) -> list[str]:
    meta = getattr(reader, "metadata", None)
    if not meta:
        return []
    lines: list[str] = []
    for label, attr in [
        ("Title", "title"),
        ("Author", "author"),
        ("Subject", "subject"),
        ("Creator", "creator"),
    ]:
        val = getattr(meta, attr, None)
        if val and str(val).strip():
            lines.append(f"{label}: {str(val).strip()}")

    for label, raw_key in [("PDF Creation Date", "/CreationDate"), ("PDF Modified Date", "/ModDate")]:
        raw_val = meta.get(raw_key) if isinstance(meta, dict) else None
        formatted = _format_pdf_date(raw_val)
        if formatted:
            lines.append(f"{label}: {formatted}")
    return lines


def validate_and_prepare_document(
    filename: str,
    file_bytes: bytes,
    max_size_bytes: int,
    max_size_mb: int,
) -> tuple[str, str]:
    """
    Validates and extracts structured text, dates, and metadata from a PDF/TXT/MD/CSV document.
    Returns (document_title, formatted_extracted_text).
    """
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded document is empty.",
        )

    if len(file_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded document exceeds the {max_size_mb} MB size limit.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document format '{ext or 'unknown'}'. Allowed: {allowed}.",
        )

    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            total_pages = len(reader.pages)
            if total_pages == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded PDF has no pages.",
                )

            meta_lines = _extract_pdf_metadata_lines(reader)
            page_chunks: list[str] = []
            front_pages_text: list[str] = []

            for page_idx, page in enumerate(reader.pages[:MAX_PDF_PAGES], start=1):
                raw_text = (page.extract_text() or "").strip()
                if len(raw_text) < 40:
                    try:
                        layout_text = (page.extract_text(extraction_mode="layout") or "").strip()
                        if len(layout_text) > len(raw_text):
                            raw_text = layout_text
                    except Exception:
                        pass

                cleaned = _clean_extracted_text(raw_text)
                if cleaned:
                    page_chunks.append(f"--- Page {page_idx} ---\n{cleaned}")
                    if page_idx <= 3:
                        front_pages_text.append(cleaned)

            full_body = "\n\n".join(page_chunks)[:MAX_EXTRACTED_CHARS].strip()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF could not be read or is corrupted.",
            ) from exc

        if not full_body:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No selectable text could be extracted from this PDF. "
                    "Please upload a text-based PDF, a TXT/MD document, or enter a topic name."
                ),
            )

        detected_dates = _extract_date_candidates("\n".join(front_pages_text))
        header_parts = [f"[Uploaded PDF: {filename} | Pages: {total_pages}]"]
        if meta_lines:
            header_parts.append("[PDF Metadata]\n" + "\n".join(meta_lines))
        if detected_dates:
            header_parts.append("[Detected Dates in Front Pages]: " + ", ".join(detected_dates))

        return filename, "\n\n".join(header_parts) + "\n\n[Extracted Document Content]:\n" + full_body

    text_content = _clean_extracted_text(file_bytes.decode("utf-8", errors="replace"))
    if not text_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded text document contains no readable content.",
        )

    detected_dates = _extract_date_candidates(text_content[:5000])
    header = f"[Uploaded Document ({filename}) Content]"
    if detected_dates:
        header += f"\n[Detected Dates]: {', '.join(detected_dates)}"
    return filename, f"{header}\n{text_content[:MAX_EXTRACTED_CHARS]}"


def validate_and_prepare_image(
    filename: str,
    file_bytes: bytes,
    max_size_bytes: int,
    max_size_mb: int,
) -> str:
    """Validates image size, extension, and decodability, returning base64 ASCII string."""
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image is empty.",
        )

    if len(file_bytes) > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded photo exceeds the {max_size_mb} MB size limit.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported photo format '{ext or 'unknown'}'. Allowed: {allowed}.",
        )

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, Exception) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image is corrupted or not a valid image file.",
        ) from exc

    return base64.b64encode(file_bytes).decode("ascii")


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
            available = any(m == target for m in models)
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


def _extract_topic_query(user_prompt: str) -> str:
    for line in user_prompt.splitlines():
        if line.lower().startswith("topic"):
            _, _, rest = line.partition(":")
            if rest.strip():
                return rest.strip()
    return user_prompt.strip()[:200]


def _decide_and_fetch_mcp_web_context(
    settings: Settings,
    user_prompt: str,
) -> tuple[Optional[str], list[RagSourceItem]]:
    """
    Uses Ollama tool-calling with tools discovered from the Tavily MCP server
    (plus a recency safety net) to fetch live web context when the local LLM lacks
    up-to-date or unfamiliar topic knowledge.
    """
    topic_query = _extract_topic_query(user_prompt)
    today_str = datetime.now().strftime("%Y-%m-%d")

    try:
        mcp_tools = list_mcp_tools_for_ollama(settings)
    except Exception:
        mcp_tools = []

    search_queries: list[str] = []

    if mcp_tools:
        gate_system = (
            f"Today's date is {today_str}. You are deciding whether you need live web search "
            "before writing exam questions. Your training knowledge has a cutoff and you do NOT "
            "know recent events, current-year facts (2025/2026+), recent releases, or unfamiliar topics. "
            "If the topic involves current dates, recent updates, real-world events/people/products you "
            "are not 100% certain about, call `tavily_web_search` with 1-2 focused queries. "
            "Only if it is timeless textbook knowledge you are completely confident about, reply with `KNOWLEDGE_SUFFICIENT`."
        )
        gate_payload = {
            "model": settings.ollama_model,
            "stream": False,
            "tools": mcp_tools,
            "options": {"temperature": 0.1, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": gate_system},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=45.0) as client:
                gate_resp = client.post(f"{settings.ollama_base_url}/api/chat", json=gate_payload)
            if gate_resp.status_code == 200:
                msg = gate_resp.json().get("message", {})
                for tc in msg.get("tool_calls", []) or []:
                    fn = tc.get("function", {})
                    if fn.get("name") == "tavily_web_search":
                        args = fn.get("arguments", {})
                        if isinstance(args, str):
                            args = json.loads(args)
                        q = str(args.get("query", "")).strip()
                        if q and q not in search_queries:
                            search_queries.append(q)
        except Exception:
            pass

    # Deterministic recency safety net if user explicitly asks about 2025/2026/current/latest info
    if not search_queries and _RECENCY_PATTERN.search(user_prompt):
        search_queries.append(topic_query)

    if not search_queries:
        return None, []

    all_chunks: list[RagChunk] = []
    for query in search_queries[:2]:
        search_payload = call_tavily_mcp_search(
            settings,
            query=query,
            max_results=5,
            search_depth="advanced",
            topic="news" if "news" in user_prompt.lower() else "general",
        )
        if not search_payload.get("configured", False):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "This topic requires live web search via the Tavily MCP server to avoid "
                    "hallucination, but TAVILY_API_KEY is not configured in .env yet."
                ),
            )
        if search_payload.get("error"):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Tavily MCP search failed: {search_payload['error']}",
            )
        chunks, _ = build_chunks_from_tavily(search_payload)
        all_chunks.extend(chunks)

    if not all_chunks:
        return None, []

    top_chunks = retrieve_relevant_chunks(settings, topic_query, all_chunks, top_k=8)
    formatted_context, sources = format_rag_context(top_chunks)
    return formatted_context, sources


def _prepare_document_rag_context(
    settings: Settings,
    user_prompt: str,
    extracted_text: str,
    document_name: str,
) -> tuple[str, list[RagSourceItem]]:
    """Chunks uploaded document text and applies vector RAG retrieval when large."""
    source_item = RagSourceItem(title=document_name, url="", sourceType="document")
    if len(extracted_text) <= 14000:
        return extracted_text, [source_item]

    header_end = extracted_text.find("[Extracted Document Content]:")
    header_block = extracted_text[:header_end].strip() if header_end > 0 else ""
    body_text = (
        extracted_text[header_end + len("[Extracted Document Content]:") :].strip()
        if header_end >= 0
        else extracted_text
    )

    chunks: list[RagChunk] = []
    if header_block:
        chunks.append(
            RagChunk(
                text=header_block,
                source_title=document_name,
                source_type="document",
                is_pinned=True,
            )
        )

    raw_pieces = chunk_text(body_text, chunk_size=1400, overlap=200)
    for idx, piece in enumerate(raw_pieces):
        chunks.append(
            RagChunk(
                text=piece,
                source_title=document_name,
                source_type="document",
                is_pinned=(idx == 0),  # Always keep front page (title, authors, dates)
            )
        )

    top_chunks = retrieve_relevant_chunks(settings, _extract_topic_query(user_prompt), chunks, top_k=10)
    formatted_context, _ = format_rag_context(top_chunks)
    return formatted_context, [source_item]


def generate_questions_with_ollama(
    settings: Settings,
    system_prompt: str,
    user_prompt: str,
    question_count: int,
    image_base64: Optional[str] = None,
    extracted_text: Optional[str] = None,
    document_name: str = "Uploaded Document",
) -> AiGenerateResponse:
    target_model = settings.ollama_model

    if image_base64 is not None:
        if not settings.ollama_vision_model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"The active Ollama model '{settings.ollama_model}' is text-only and cannot process photos. "
                    "Please upload a PDF/text file or enter a topic, or pull a vision model "
                    "(e.g. 'ollama pull qwen2.5vl:7b') and set OLLAMA_VISION_MODEL in .env."
                ),
            )
        target_model = settings.ollama_vision_model

    rag_used = False
    rag_sources: list[RagSourceItem] = []
    combined_prompt = user_prompt.strip()

    if extracted_text:
        doc_context, doc_sources = _prepare_document_rag_context(
            settings, user_prompt, extracted_text, document_name
        )
        combined_prompt = f"{combined_prompt}\n\n{doc_context}"
        rag_used = True
        rag_sources.extend(doc_sources)
    elif image_base64 is None:
        web_context, web_sources = _decide_and_fetch_mcp_web_context(settings, user_prompt)
        if web_context:
            combined_prompt = (
                f"{combined_prompt}\n\n"
                "[Retrieved Live Web Context via Tavily MCP + RAG — ground all questions strictly in these facts and dates]:\n"
                f"{web_context}"
            )
            rag_used = True
            rag_sources.extend(web_sources)

    user_message: dict = {
        "role": "user",
        "content": combined_prompt,
    }
    if image_base64 is not None:
        user_message["images"] = [image_base64]

    estimated_tokens = (len(system_prompt) + len(combined_prompt)) // 3
    num_ctx = min(32768, max(8192, estimated_tokens + 2048))

    payload = {
        "model": target_model,
        "stream": False,
        "format": AiGenerateResponse.model_json_schema(),
        "options": {
            "temperature": 0.5,
            "num_ctx": num_ctx,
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
        ragUsed=rag_used,
        sources=rag_sources,
    )
