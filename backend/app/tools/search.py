"""Web search: DuckDuckGo first (free, no key), Tavily as an optional fallback.

Every backend returns the same shape: [{"title": ..., "url": ..., "snippet": ...}],
so the Researcher never needs to know which search engine answered.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from ddgs import DDGS

from app import http
from app.config import settings

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
DDG_TIMEOUT_SECONDS = 8         # hard cap on one DuckDuckGo search
DDG_PAUSE_SECONDS = 120         # after a DuckDuckGo failure, skip it for 2 minutes
_ddg_paused_until = 0.0         # time.monotonic() value; 0 = not paused
_ddg_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ddg")


def _search_ddg(query: str, k: int) -> list[dict]:
    """Search DuckDuckGo through the `ddgs` package, giving up after DDG_TIMEOUT_SECONDS."""
    future = _ddg_pool.submit(lambda: DDGS(timeout=5).text(query, max_results=k) or [])
    raw = future.result(timeout=DDG_TIMEOUT_SECONDS)  # raises TimeoutError if DDG hangs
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
    provider = settings.search_provider if settings.tavily_api_key else "duckduckgo"
    # Circuit breaker: once DuckDuckGo has failed (error, timeout or no results),
    # go straight to Tavily for a while instead of waiting on it again.
    # Only when Tavily is configured, otherwise DuckDuckGo is our only option.
    ddg_paused = settings.tavily_api_key and time.monotonic() < _ddg_paused_until
    if provider != "tavily" and not ddg_paused:
        try:
            results = _search_ddg(query, k)
            if results:
                return _clean(results, k)
            problem = "no results"
        except Exception as exc:  # ddgs raises several error types; any of them means "try the fallback"
            problem = f"{type(exc).__name__}: {exc}"
        logger.warning("DuckDuckGo failed for %r (%s); pausing it for %ds",
                       query, problem, DDG_PAUSE_SECONDS)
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
