import io
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import app
from app.schemas import AiGenerateResponse, QuestionItem

client = TestClient(app)


def test_health_endpoint():
    with patch("app.main.check_ollama_health", return_value=(True, True)):
        resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "UP"
    assert data["provider"] == "ollama"
    assert data["ollamaReachable"] is True
    assert data["modelAvailable"] is True
    assert "maxFileSizeMb" in data


def test_ollama_unreachable_returns_503():
    cfg = Settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        ollama_vision_model="",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
    with (
        patch("app.main.get_settings", return_value=cfg),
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
    cfg = Settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        ollama_vision_model="",
        ai_service_port=8000,
        max_file_size_mb=1,
        max_file_size_bytes=1024 * 1024,
    )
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
    cfg = Settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        ollama_vision_model="",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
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
    assert "Unsupported file format" in resp.json()["detail"]


def test_image_rejected_clearly_when_text_only_model():
    cfg = Settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        ollama_vision_model="",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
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


def test_text_document_upload_with_mocked_ollama():
    cfg = Settings(
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        ollama_vision_model="",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
    mocked_resp = AiGenerateResponse(
        detectedTopic="Operating Systems",
        summary="Covers CPU scheduling.",
        questions=[
            QuestionItem(
                questionNumber=1,
                questionText="Which scheduling algorithm can cause starvation?",
                questionType="MCQ",
                options=["Round Robin", "FCFS", "SJF", "FIFO"],
                correctAnswer="SJF",
                explanation="Long processes may wait indefinitely if short jobs keep arriving.",
            )
        ],
    )

    with (
        patch("app.main.get_settings", return_value=cfg),
        patch("app.main.generate_questions_with_ollama", return_value=mocked_resp),
    ):
        resp = client.post(
            "/api/ai/generate-questions",
            data={
                "system_prompt": "You are a teacher.",
                "user_prompt": "Generate 1 question.",
                "question_count": "1",
                "input_type": "FILE",
            },
            files={"file": ("notes.txt", b"SJF and Round Robin scheduling", "text/plain")},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["detectedTopic"] == "Operating Systems"
    assert data["questions"][0]["correctAnswer"] == "SJF"
