import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import app
from app.ollama_service import _clean_extracted_text, _extract_date_candidates, _format_pdf_date
from app.rag_pipeline import build_chunks_from_tavily, chunk_text, retrieve_relevant_chunks
from app.schemas import AiGenerateResponse, QuestionItem

client = TestClient(app)

DEFAULT_MCP_PATH = str((Path(__file__).resolve().parent.parent.parent / "mcp-server" / "tavily_mcp_server.py").resolve())


def _make_settings(**overrides) -> Settings:
    base = {
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "qwen2.5:7b",
        "ollama_embed_model": "mxbai-embed-large",
        "ollama_vision_model": "",
        "tavily_api_key": "",
        "mcp_server_path": DEFAULT_MCP_PATH,
        "ai_service_port": 8000,
        "max_file_size_mb": 5,
        "max_file_size_bytes": 5 * 1024 * 1024,
    }
    base.update(overrides)
    return Settings(**base)


def test_health_endpoint():
    with patch("app.main.check_ollama_health", return_value=(True, True)):
        resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "UP"
    assert data["provider"] == "ollama"
    assert data["ollamaReachable"] is True
    assert data["modelAvailable"] is True
    assert "embedModel" in data
    assert "tavilyConfigured" in data


def test_pdf_date_and_research_paper_helpers():
    assert _format_pdf_date("D:20240515143022+05'30'") == "2024-05-15 14:30:22"
    sample = "Published: 15 December 2024. Submitted on 2024-11-01. arXiv:2411.01234v2. In-\nformation retrieval."
    cleaned = _clean_extracted_text(sample)
    assert "Information retrieval." in cleaned
    dates = _extract_date_candidates(cleaned)
    assert "15 December 2024" in dates
    assert "2024-11-01" in dates
    assert "arXiv:2411.01234v2" in dates


def test_rag_chunking_and_retrieval():
    cfg = _make_settings()
    payload = {
        "configured": True,
        "answer": "Summary of 2026 release.",
        "results": [
            {
                "title": "Release Notes 2026",
                "url": "https://example.com/2026",
                "published_date": "2026-03-10",
                "content": " ".join(["Python 3.14 released with new JIT improvements."] * 30),
            }
        ],
    }
    chunks, answer = build_chunks_from_tavily(payload)
    assert answer == "Summary of 2026 release."
    assert len(chunks) >= 2
    assert len(chunk_text("Sentence one. Sentence two.", chunk_size=20, overlap=5)) >= 1

    with patch("app.rag_pipeline.embed_texts_ollama", return_value=None):
        selected = retrieve_relevant_chunks(cfg, "Python JIT", chunks, top_k=2)
    assert len(selected) == 2
    assert selected[0].is_pinned is True


def test_recency_topic_triggers_mcp_and_blocks_without_tavily_key():
    cfg = _make_settings(tavily_api_key="")
    gate_response = MagicMock(status_code=200)
    gate_response.json.return_value = {
        "message": {
            "tool_calls": [
                {"function": {"name": "tavily_web_search", "arguments": {"query": "AI news 2026"}}}
            ]
        }
    }

    with (
        patch("app.main.get_settings", return_value=cfg),
        patch("app.ollama_service.list_mcp_tools_for_ollama", return_value=[{"type": "function", "function": {"name": "tavily_web_search"}}]),
        patch("app.ollama_service.httpx.Client.post", return_value=gate_response),
    ):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Topic: Latest AI breakthroughs in 2026. Generate 1 question.",
                "question_count": "1",
                "input_type": "TOPIC",
            },
        )
    assert resp.status_code == 503
    assert "TAVILY_API_KEY" in resp.json()["detail"]


def test_recency_topic_with_tavily_mcp_and_ollama():
    cfg = _make_settings(tavily_api_key="tvly-test-key")
    gate_response = MagicMock(status_code=200)
    gate_response.json.return_value = {
        "message": {
            "tool_calls": [
                {"function": {"name": "tavily_web_search", "arguments": {"query": "Latest AI breakthroughs 2026"}}}
            ]
        }
    }
    gen_response = MagicMock(status_code=200)
    gen_response.json.return_value = {
        "message": {
            "content": json.dumps(
                {
                    "detectedTopic": "AI Breakthroughs 2026",
                    "summary": "Covers major 2026 AI updates retrieved via Tavily.",
                    "questions": [
                        {
                            "questionNumber": 1,
                            "questionText": "Which 2026 update was highlighted in the retrieved report?",
                            "questionType": "SHORT_ANSWER",
                            "options": [],
                            "correctAnswer": "MCP Tool Standardization",
                            "explanation": "Reported in the March 2026 industry roundup.",
                        }
                    ],
                }
            )
        }
    }

    tavily_payload = {
        "configured": True,
        "answer": "MCP Tool Standardization was adopted in 2026.",
        "results": [
            {
                "title": "2026 AI Report",
                "url": "https://example.com/ai-2026",
                "published_date": "2026-03-01",
                "content": "In March 2026, MCP Tool Standardization became widely adopted across local LLM runtimes.",
            }
        ],
    }

    with (
        patch("app.main.get_settings", return_value=cfg),
        patch("app.ollama_service.list_mcp_tools_for_ollama", return_value=[{"type": "function", "function": {"name": "tavily_web_search"}}]),
        patch("app.ollama_service.call_tavily_mcp_search", return_value=tavily_payload),
        patch("app.rag_pipeline.embed_texts_ollama", return_value=None),
        patch("app.ollama_service.httpx.Client.post", side_effect=[gate_response, gen_response]),
    ):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Topic: Latest AI breakthroughs in 2026. Generate 1 question.",
                "question_count": "1",
                "input_type": "TOPIC",
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ragUsed"] is True
    assert len(data["sources"]) == 1
    assert data["sources"][0]["url"] == "https://example.com/ai-2026"
    assert data["questions"][0]["correctAnswer"] == "MCP Tool Standardization"


def test_ollama_unreachable_returns_503():
    cfg = _make_settings()
    with (
        patch("app.main.get_settings", return_value=cfg),
        patch("app.ollama_service.list_mcp_tools_for_ollama", return_value=[]),
        patch("app.ollama_service.httpx.Client.post", side_effect=httpx.ConnectError("Connection refused")),
    ):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Topic: Binary Trees. Generate 2 questions.",
                "question_count": "2",
                "input_type": "TOPIC",
            },
        )
    assert resp.status_code == 503
    assert "Ollama is unreachable" in resp.json()["detail"]


def test_oversized_file_rejected_with_413():
    cfg = _make_settings(max_file_size_mb=1, max_file_size_bytes=1024 * 1024)
    big_content = b"a" * (1024 * 1024 + 10)
    with patch("app.main.get_settings", return_value=cfg):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Generate 2 questions.",
                "question_count": "2",
                "input_type": "FILE",
            },
            files={"file": ("large.txt", big_content, "text/plain")},
        )
    assert resp.status_code == 413
    assert "size limit" in resp.json()["detail"]


def test_unsupported_extension_rejected_with_400():
    cfg = _make_settings()
    with patch("app.main.get_settings", return_value=cfg):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Generate 2 questions.",
                "question_count": "2",
                "input_type": "FILE",
            },
            files={"file": ("script.exe", b"binary", "application/octet-stream")},
        )
    assert resp.status_code == 400
    assert "Unsupported document format" in resp.json()["detail"]


def test_image_rejected_clearly_when_text_only_model():
    cfg = _make_settings()
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color="blue").save(buf, format="PNG")
    img_bytes = buf.getvalue()

    with patch("app.main.get_settings", return_value=cfg):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Generate 1 question.",
                "question_count": "1",
                "input_type": "IMAGE",
            },
            files={"file": ("blue.png", img_bytes, "image/png")},
        )

    assert resp.status_code == 400
    assert "text-only" in resp.json()["detail"]
