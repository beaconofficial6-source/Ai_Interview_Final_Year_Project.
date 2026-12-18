# AI Question Generator

A full-stack **AI Question Generator** with an **MCP + RAG Pipeline** built with:
- **Frontend**: React + Vite (`frontend/`) — single-page studio with 2 input sections (**Topic / Title** + **Upload File** supporting PDF, documents, and images), interactive Review & Practice Quiz modes, and RAG source citations.
- **Backend**: Spring Boot 3.4 + Java 21 (`backend/`) — constructs prompts server-side (never exposed to the UI), forwards requests to FastAPI, and persists results + grounded sources in MySQL.
- **AI & RAG Service**: Python 3.12 + FastAPI (`ai-service/`) — extracts text/metadata/dates from PDFs & documents, detects when a topic requires current-date or unknown facts, calls the **Tavily MCP Server** via `mcp` (`stdio`), ranks chunks with **Ollama `mxbai-embed-large`** embeddings, and generates structured JSON questions with **Ollama `qwen2.5:7b`**.
- **MCP Server**: Python MCP Server (`mcp-server/tavily_mcp_server.py`) — exposes `tavily_web_search` via the Model Context Protocol (`MCPServer`).
- **Database**: MySQL 8 (`database/schema.sql`) — stores generation metadata, questions, and RAG source citations.

## 1. Configure `.env`

Open the root `.env` file and add your **Tavily API key**:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_EMBED_MODEL=mxbai-embed-large
OLLAMA_VISION_MODEL=

# Add your Tavily API key here for live web search on current topics
TAVILY_API_KEY=your_tavily_api_key_here

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=ai_question_generator
MYSQL_USER=root
MYSQL_PASSWORD=root

MAX_FILE_SIZE_MB=5
```

> **Note**: `ai-service` automatically launches `mcp-server/tavily_mcp_server.py` over MCP `stdio` whenever `qwen2.5:7b` needs live web search. You do **not** need a separate terminal for the MCP server.

## 2. Ensure Ollama Models Are Available

```powershell
ollama list
# Expect: qwen2.5:7b and mxbai-embed-large
```

## 3. Run Python FastAPI AI Service (`ai-service/`)

```powershell
cd ai-service
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 4. Run Spring Boot Backend (`backend/`)

```powershell
$env:JAVA_HOME = "C:\Program Files\Java\jdk-23"
cd backend
mvn spring-boot:run
```

## 5. Run React Frontend (`frontend/`)

```powershell
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser.
