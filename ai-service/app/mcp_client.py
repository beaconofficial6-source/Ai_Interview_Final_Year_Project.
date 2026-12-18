import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import Settings


def _build_server_params(settings: Settings) -> StdioServerParameters:
    server_path = str(Path(settings.mcp_server_path).resolve())
    env = os.environ.copy()
    if settings.tavily_api_key:
        env["TAVILY_API_KEY"] = settings.tavily_api_key
    return StdioServerParameters(
        command=sys.executable,
        args=[server_path],
        env=env,
    )


async def _list_tools_async(settings: Settings) -> list[dict[str, Any]]:
    params = _build_server_params(settings)
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.list_tools()
            ollama_tools: list[dict[str, Any]] = []
            for tool in result.tools:
                ollama_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": tool.name,
                            "description": tool.description or "",
                            "parameters": tool.inputSchema or {"type": "object", "properties": {}},
                        },
                    }
                )
            return ollama_tools


async def _call_tool_async(
    settings: Settings,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    params = _build_server_params(settings)
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            raw_text = ""
            for block in result.content:
                if hasattr(block, "text"):
                    raw_text += block.text
            if not raw_text:
                return {"configured": False, "error": "Empty response from MCP tool.", "results": []}
            return json.loads(raw_text)


def _run_coro(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def list_mcp_tools_for_ollama(settings: Settings) -> list[dict[str, Any]]:
    """Discovers tools exposed by the Tavily MCP server and converts them to Ollama tool format."""
    return _run_coro(_list_tools_async(settings))


def call_tavily_mcp_search(
    settings: Settings,
    query: str,
    max_results: int = 5,
    search_depth: str = "advanced",
    topic: str = "general",
) -> dict[str, Any]:
    """Invokes tavily_web_search on the MCP server over stdio transport."""
    return _run_coro(
        _call_tool_async(
            settings,
            "tavily_web_search",
            {
                "query": query,
                "max_results": max_results,
                "search_depth": search_depth,
                "topic": topic,
            },
        )
    )
