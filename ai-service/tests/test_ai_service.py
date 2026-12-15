import io
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import app
from app.schemas import AiGenerateResponse, QuestionItem

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "UP"
    assert data["service"] == "fastapi-ai-service"
    assert "maxFileSizeMb" in data


def test_missing_api_key_returns_503():
    unconfigured = Settings(
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
    with patch("app.main.get_settings", return_value=unconfigured):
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
    assert "GEMINI_API_KEY" in resp.json()["detail"]


def test_oversized_file_rejected_with_413():
    configured = Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        ai_service_port=8000,
        max_file_size_mb=1,
        max_file_size_bytes=1024 * 1024,
    )
    big_content = b"a" * (1024 * 1024 + 10)
    with patch("app.main.get_settings", return_value=configured):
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
    configured = Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
    with patch("app.main.get_settings", return_value=configured):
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


def test_image_upload_with_mocked_gemini():
    configured = Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        ai_service_port=8000,
        max_file_size_mb=5,
        max_file_size_bytes=5 * 1024 * 1024,
    )
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color="blue").save(buf, format="PNG")
    img_bytes = buf.getvalue()

    mocked_resp = AiGenerateResponse(
        detectedTopic="Color Theory",
        summary="Generated from uploaded PNG image.",
        questions=[
            QuestionItem(
                questionNumber=1,
                questionText="What primary color is shown in the image?",
                questionType="MCQ",
                options=["Red", "Blue", "Green", "Yellow"],
                correctAnswer="Blue",
                explanation="The uploaded image is solid blue.",
            )
        ],
    )

    with (
        patch("app.main.get_settings", return_value=configured),
        patch("app.main.generate_questions_with_gemini", return_value=mocked_resp),
    ):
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

    assert resp.status_code == 200
    data = resp.json()
    assert data["detectedTopic"] == "Color Theory"
    assert len(data["questions"]) == 1
    assert data["questions"][0]["correctAnswer"] == "Blue"
