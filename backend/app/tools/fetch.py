"""Download a web page and extract its main article text (no menus, ads or footers)."""

import logging

import httpx
import trafilatura

from app import http

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10
MIN_WORDS = 100  # pages shorter than this are usually cookie walls, logins or error pages
HEADERS = {
    # Some sites refuse requests that don't look like a normal browser.
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
}


def fetch_text(url: str, client: httpx.Client | None = None) -> str | None:
    """Return the clean article text of `url`, or None if it can't be used.

    None means: download failed, it's a PDF / not HTML, or there's too little text.
    A dead website must never crash a research run, so every error becomes None.
    `client` lets tests pass a fake HTTP client.
    """
    if url.lower().split("?")[0].endswith(".pdf"):
        return None

    try:
        if client is None:
            with httpx.Client(transport=http.transport(), headers=HEADERS,
                              timeout=TIMEOUT_SECONDS, follow_redirects=True) as c:
                response = c.get(url)
        else:
            response = client.get(url)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.info("Could not fetch %s: %s", url, exc)
        return None

    if "html" not in response.headers.get("content-type", ""):
        return None

    text = trafilatura.extract(response.text, include_comments=False, include_tables=False)
    if not text or len(text.split()) < MIN_WORDS:
        return None
    return text
