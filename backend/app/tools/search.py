"""Web search: DuckDuckGo first (free, no key), Tavily as an optional fallback.

Every backend returns the same shape: [{"title": ..., "url": ..., "snippet": ...}],
so the Researcher never needs to know which search engine answered.
"""

import logging
import time

import httpx
from ddgs import DDGS

from app import http
from app.config import settings

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
DDG_PAUSE_SECONDS = 600         # after a DuckDuckGo failure, skip it for 10 minutes
_ddg_paused_until = 0.0         # time.monotonic() value; 0 = not paused


def _search_ddg(query: str, k: int) -> list[dict]:
    """Search DuckDuckGo through the `ddgs` package."""
    raw = DDGS().text(query, max_results=k) or []
    return [
        {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
        for r in raw
    ]


def _search_tavily(query: str, k: int) -> list[dict]:
    """Search with Tavily's REST API (only used when TAVILY_API_KEY is set)."""
    with httpx.Client(transport=http.transport(), timeout=15) as client:
        response = client.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
            json={"query": query, "max_results": k},
        )
    response.raise_for_status()
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
        for r in response.json().get("results", [])
    ]


def web_search(query: str, k: int = 3) -> list[dict]:
    """Return up to k results as [{title, url, snippet}]. Never raises: returns [] on failure.

    DuckDuckGo can rate-limit or block cloud servers, which is why the Tavily
    fallback exists for production.
    """
    global _ddg_paused_until
    # Circuit breaker: once DuckDuckGo has failed, go straight to Tavily for a while
    # instead of wasting seconds on a search that will probably fail again.
    # Only when Tavily is configured, otherwise DuckDuckGo is our only option.
    ddg_paused = settings.tavily_api_key and time.monotonic() < _ddg_paused_until
    if not ddg_paused:
        try:
            results = _search_ddg(query, k)
            if results:
                return _clean(results, k)
            logger.warning("DuckDuckGo returned no results for %r", query)
        except Exception as exc:  # ddgs raises several error types; any of them means "try the fallback"
            logger.warning("DuckDuckGo search failed for %r: %s; pausing it for %ds",
                           query, exc, DDG_PAUSE_SECONDS)
            _ddg_paused_until = time.monotonic() + DDG_PAUSE_SECONDS

    if settings.tavily_api_key:
        try:
            return _clean(_search_tavily(query, k), k)
        except Exception as exc:
            logger.warning("Tavily search failed for %r: %s", query, exc)
    return []


def _clean(results: list[dict], k: int) -> list[dict]:
    """Drop results without a URL and keep at most k."""
    return [r for r in results if r["url"].startswith("http")][:k]
