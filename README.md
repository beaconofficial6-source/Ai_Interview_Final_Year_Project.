# AI Question Generator

A full-stack **AI Question Generator** built with:
- **Frontend**: React + Vite (`frontend/`) — single-page studio supporting Topic Name, PDF/Document upload, and Photo/Image upload with client-side size limit validation and interactive Practice Quiz mode.
- **Backend**: Spring Boot 3.4 + Java 21 (`backend/`) — receives requests, constructs the **System Prompt + Topic + Additional Comments + Question Count**, forwards requests/files to FastAPI, and persists results in MySQL.
- **AI Processing**: Python 3.12 + FastAPI + **Ollama (`qwen2.5:7b`)** (`ai-service/`) — extracts text from PDF/documents and calls local Ollama `/api/chat` with structured JSON schema output.
- **Database**: MySQL 8 (`database/schema.sql`) — stores generation metadata, system prompts, and generated questions.

## 1. Configure `.env`

Check the root `.env` file:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_VISION_MODEL=

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=ai_question_generator
MYSQL_USER=root
MYSQL_PASSWORD=root

MAX_FILE_SIZE_MB=5
```

> **Upload Size Limit**: Document and photo uploads are capped at `5 MB` (`MAX_FILE_SIZE_MB=5`) across React, Spring Boot, and FastAPI.  
> **Note on Photos**: `qwen2.5:7b` is text-only. If you want photo/diagram analysis, pull a vision model (e.g. `ollama pull qwen2.5vl:7b`) and set `OLLAMA_VISION_MODEL=qwen2.5vl:7b` in `.env`.

## 2. Database Setup (MySQL)

Spring Boot auto-creates the database (`createDatabaseIfNotExist=true`) and tables (`ddl-auto=update`) on startup, or you can run `database/schema.sql` manually.

## 3. Ensure Ollama Has `qwen2.5:7b`

```powershell
ollama list
```

## 4. Run Python FastAPI AI Service (`ai-service/`)

```powershell
cd ai-service
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 5. Run Spring Boot Backend (`backend/`)

```powershell
$env:JAVA_HOME = "C:\Program Files\Java\jdk-23"
cd backend
mvn spring-boot:run
```

## 6. Run React Frontend (`frontend/`)

```powershell
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser.
