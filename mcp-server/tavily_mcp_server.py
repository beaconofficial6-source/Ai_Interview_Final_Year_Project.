import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

BASE_DIR = Path(__file__).resolve().parent
ROOT_ENV = BASE_DIR.parent / ".env"
LOCAL_ENV = BASE_DIR / ".env"

if ROOT_ENV.exists():
    load_dotenv(ROOT_ENV, override=False)
if LOCAL_ENV.exists():
    load_dotenv(LOCAL_ENV, override=True)

mcp = MCPServer("tavily-search-mcp")

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def _get_tavily_api_key() -> str:
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key or key == "your_tavily_api_key_here":
        return ""
    return key


@mcp.tool()
def tavily_web_search(
    query: str,
    max_results: int = 5,
    search_depth: str = "advanced",
    topic: str = "general",
) -> str:
    """
    Search the live web using Tavily for up-to-date facts, recent events, releases, or dates
    that may be newer than a local LLM's training cutoff.

    Args:
        query: Concise web search query.
        max_results: Number of search results to return (1-10).
        search_depth: 'basic' or 'advanced'.
        topic: 'general' or 'news'.
    """
    api_key = _get_tavily_api_key()
    if not api_key:
        return json.dumps(
            {
                "configured": False,
                "error": (
                    "TAVILY_API_KEY is not configured. Add TAVILY_API_KEY to the root .env file "
                    "to enable live web search."
                ),
                "results": [],
            }
        )

    bounded_results = max(1, min(10, int(max_results)))
    depth = search_depth if search_depth in ("basic", "advanced") else "advanced"
    search_topic = topic if topic in ("general", "news") else "general"

    payload = {
        "api_key": api_key,
        "query": query.strip(),
        "search_depth": depth,
        "topic": search_topic,
        "max_results": bounded_results,
        "include_answer": True,
        "include_raw_content": False,
    }

    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(TAVILY_SEARCH_URL, json=payload)
        if resp.status_code >= 400:
            return json.dumps(
                {
                    "configured": True,
                    "error": f"Tavily API returned HTTP {resp.status_code}: {resp.text}",
                    "results": [],
                }
            )
        data = resp.json()
    except Exception as exc:
        return json.dumps(
            {
                "configured": True,
                "error": f"Tavily search request failed: {str(exc)}",
                "results": [],
            }
        )

    formatted_results = []
    for item in data.get("results", []):
        formatted_results.append(
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "published_date": item.get("published_date", ""),
                "content": item.get("content", ""),
                "score": item.get("score", 0.0),
            }
        )

    return json.dumps(
        {
            "configured": True,
            "query": query,
            "answer": data.get("answer", ""),
            "results": formatted_results,
        }
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
