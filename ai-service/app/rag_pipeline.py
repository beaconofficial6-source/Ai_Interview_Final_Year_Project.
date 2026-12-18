from dataclasses import dataclass
import math
import re
from typing import Optional

import httpx

from app.config import Settings
from app.schemas import RagSourceItem


@dataclass
class RagChunk:
    text: str
    source_title: str
    source_url: str = ""
    published_date: str = ""
    source_type: str = "uploaded_doc"
    is_pinned: bool = False


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 180) -> list[str]:
    """Splits text into overlapping chunks preferring paragraph and sentence boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    total = len(cleaned)

    while start < total:
        end = min(total, start + chunk_size)
        if end < total:
            split_at = cleaned.rfind("\n\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind(". ", start + chunk_size // 2, end)
                if split_at != -1:
                    split_at += 1
            if split_at != -1 and split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= total:
            break
        start = max(end - overlap, start + 1)

    return chunks


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def embed_texts_ollama(settings: Settings, texts: list[str]) -> Optional[list[list[float]]]:
    """Computes dense embeddings using Ollama's /api/embed endpoint (e.g. mxbai-embed-large)."""
    if not texts:
        return []
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{settings.ollama_base_url}/api/embed",
                json={"model": settings.ollama_embed_model, "input": texts},
            )
        if resp.status_code != 200:
            return None
        data = resp.json()
        embeddings = data.get("embeddings")
        if isinstance(embeddings, list) and len(embeddings) == len(texts):
            return embeddings
        return None
    except Exception:
        return None


def _lexical_score(query: str, text: str) -> float:
    query_tokens = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
    if not query_tokens:
        return 0.0
    text_tokens = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    return len(query_tokens & text_tokens) / len(query_tokens)


def retrieve_relevant_chunks(
    settings: Settings,
    query: str,
    chunks: list[RagChunk],
    top_k: int = 8,
) -> list[RagChunk]:
    """
    Ranks chunks against query using Ollama embeddings + cosine similarity
    (with lexical fallback), while preserving pinned metadata/date chunks.
    """
    if len(chunks) <= top_k:
        return chunks

    pinned = [c for c in chunks if c.is_pinned]
    candidates = [c for c in chunks if not c.is_pinned]
    remaining_k = max(1, top_k - len(pinned))

    embeddings = embed_texts_ollama(settings, [query] + [c.text for c in candidates])
    if embeddings is not None and len(embeddings) == len(candidates) + 1:
        query_vec = embeddings[0]
        scored = [
            (_cosine_similarity(query_vec, vec), idx, chunk)
            for idx, (chunk, vec) in enumerate(zip(candidates, embeddings[1:]))
        ]
    else:
        scored = [
            (_lexical_score(query, chunk.text), idx, chunk)
            for idx, chunk in enumerate(candidates)
        ]

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = sorted(scored[:remaining_k], key=lambda item: item[1])
    return pinned + [item[2] for item in selected]


def build_chunks_from_tavily(search_payload: dict) -> tuple[list[RagChunk], str]:
    """Converts Tavily MCP search results into RagChunks plus optional Tavily summary answer."""
    chunks: list[RagChunk] = []
    answer = (search_payload.get("answer") or "").strip()
    if answer:
        chunks.append(
            RagChunk(
                text=answer,
                source_title="Tavily Web Synthesis",
                source_url="",
                source_type="tavily_web",
                is_pinned=True,
            )
        )

    for item in search_payload.get("results", []):
        title = (item.get("title") or "Web Source").strip()
        url = (item.get("url") or "").strip()
        pub_date = (item.get("published_date") or "").strip()
        content = (item.get("content") or "").strip()
        for piece in chunk_text(content, chunk_size=900, overlap=150):
            chunks.append(
                RagChunk(
                    text=piece,
                    source_title=title,
                    source_url=url,
                    published_date=pub_date,
                    source_type="tavily_web",
                )
            )
    return chunks, answer


def format_rag_context(chunks: list[RagChunk]) -> tuple[str, list[RagSourceItem]]:
    """Formats retrieved chunks for LLM grounding and collects deduplicated citations."""
    context_blocks: list[str] = []
    seen_sources: set[tuple[str, str]] = set()
    sources: list[RagSourceItem] = []

    for idx, chunk in enumerate(chunks, start=1):
        meta_parts = [chunk.source_title]
        if chunk.published_date:
            meta_parts.append(f"Date: {chunk.published_date}")
        if chunk.source_url:
            meta_parts.append(f"URL: {chunk.source_url}")
        header = " | ".join(meta_parts)
        context_blocks.append(f"[Context {idx} — {header}]\n{chunk.text}")

        key = (chunk.source_title, chunk.source_url)
        if key not in seen_sources and chunk.source_title != "Tavily Web Synthesis":
            seen_sources.add(key)
            sources.append(
                RagSourceItem(
                    title=chunk.source_title,
                    url=chunk.source_url,
                    sourceType=chunk.source_type,
                )
            )

    return "\n\n".join(context_blocks), sources
