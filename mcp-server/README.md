# Tavily MCP Server

An official **Model Context Protocol (MCP)** server (`stdio` transport) exposing Tavily live web search for the AI Question Generator RAG pipeline.

## Setup
Add your Tavily API key to the root `.env` file:
```env
TAVILY_API_KEY=tvly-your_key_here
```

## Tool Exposed
- `tavily_web_search(query, max_results=5, search_depth="advanced", topic="general")`

## Run Standalone (stdio)
```powershell
cd ..\ai-service
.\.venv\Scripts\python.exe ..\mcp-server\tavily_mcp_server.py
```
