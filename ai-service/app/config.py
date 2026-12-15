from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = BASE_DIR.parent / ".env"
LOCAL_ENV_PATH = BASE_DIR / ".env"

# Load root .env first, then allow service-local .env overrides if present
if ROOT_ENV_PATH.exists():
    load_dotenv(ROOT_ENV_PATH, override=False)
if LOCAL_ENV_PATH.exists():
    load_dotenv(LOCAL_ENV_PATH, override=True)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    ai_service_port: int
    max_file_size_mb: int
    max_file_size_bytes: int

    @property
    def is_api_key_configured(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your_gemini_api_key_here"


def get_settings() -> Settings:
    max_mb = int(os.getenv("MAX_FILE_SIZE_MB", "5"))
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        ai_service_port=int(os.getenv("AI_SERVICE_PORT", "8000")),
        max_file_size_mb=max_mb,
        max_file_size_bytes=max_mb * 1024 * 1024,
    )
