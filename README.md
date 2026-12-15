# AI Question Generator

A full-stack **AI Question Generator** built with:
- **Frontend**: React + Vite (`frontend/`) — single-page interface supporting Topic Name, PDF/Document upload, and Photo/Image upload with client-side size limit validation.
- **Backend**: Spring Boot 3.4 + Java 21 (`backend/`) — receives requests, constructs the **System Prompt + Topic + Additional Comments + Question Count**, forwards requests/files to FastAPI, and persists results in MySQL.
- **AI Processing**: Python 3.12 + FastAPI + Google Gemini (`ai-service/`) — processes topics, PDFs/documents, and images via `google-genai` and returns structured JSON questions.
- **Database**: MySQL 8 (`database/schema.sql`) — stores generation metadata, system prompts, and generated questions.

## 1. Configure `.env`

Open the root `.env` file and add your Gemini API key and MySQL credentials:

```env
GEMINI_API_KEY=your_actual_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=ai_question_generator
MYSQL_USER=root
MYSQL_PASSWORD=root

MAX_FILE_SIZE_MB=5
```

> **Upload Size Limit**: Both PDF/document uploads and photo/image uploads are capped at `5 MB` (`MAX_FILE_SIZE_MB=5`) across React, Spring Boot, and FastAPI.

## 2. Database Setup (MySQL)

Spring Boot auto-creates the database (`createDatabaseIfNotExist=true`) and tables (`ddl-auto=update`) on startup, or you can run `database/schema.sql` manually in MySQL Workbench / CLI.

## 3. Run Python FastAPI AI Service (`ai-service/`)

```powershell
cd ai-service
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 4. Run Spring Boot Backend (`backend/`)

```powershell
cd backend
mvn spring-boot:run
```

Backend runs on `http://localhost:8080`.

## 5. Run React Frontend (`frontend/`)

```powershell
cd frontend
npm run dev
```

Frontend runs on `http://localhost:5173`.
