from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_ENV_PATH = BASE_DIR.parent / ".env"
LOCAL_ENV_PATH = BASE_DIR / ".env"
DEFAULT_MCP_SERVER_PATH = BASE_DIR.parent / "mcp-server" / "tavily_mcp_server.py"

# Load root .env first, then allow service-local .env overrides if present
if ROOT_ENV_PATH.exists():
    load_dotenv(ROOT_ENV_PATH, override=False)
if LOCAL_ENV_PATH.exists():
    load_dotenv(LOCAL_ENV_PATH, override=True)


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    ollama_model: str
    ollama_embed_model: str
    ollama_vision_model: str
    tavily_api_key: str
    mcp_server_path: str
    ai_service_port: int
    max_file_size_mb: int
    max_file_size_bytes: int

    @property
    def is_tavily_configured(self) -> bool:
        key = self.tavily_api_key.strip()
        return bool(key) and key != "your_tavily_api_key_here"


def get_settings() -> Settings:
    max_mb = int(os.getenv("MAX_FILE_SIZE_MB", "5"))
    return Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip() or "qwen2.5:7b",
        ollama_embed_model=os.getenv("OLLAMA_EMBED_MODEL", "mxbai-embed-large").strip() or "mxbai-embed-large",
        ollama_vision_model=os.getenv("OLLAMA_VISION_MODEL", "").strip(),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        mcp_server_path=os.getenv("MCP_SERVER_PATH", str(DEFAULT_MCP_SERVER_PATH)).strip(),
        ai_service_port=int(os.getenv("AI_SERVICE_PORT", "8000")),
        max_file_size_mb=max_mb,
        max_file_size_bytes=max_mb * 1024 * 1024,
    )
