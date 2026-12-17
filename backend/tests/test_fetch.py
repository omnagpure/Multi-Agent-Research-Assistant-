"""Tests for fetch_text using a fake HTTP server (httpx.MockTransport, no network)."""

import httpx

from app.tools.fetch import fetch_text

ARTICLE = " ".join(
    f"Sentence number {i} explains how electric vehicles change demand on the grid."
    for i in range(40)
)
ARTICLE_HTML = f"""<html><head><title>EVs</title></head><body>
<nav>Home | About | Contact</nav>
<article><h1>EVs and the grid</h1><p>{ARTICLE}</p></article>
<footer>Copyright 2026</footer></body></html>"""


def fake_client(status: int = 200, body: str = ARTICLE_HTML, content_type: str = "text/html") -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text=body, headers={"content-type": content_type})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_extracts_article_text():
    text = fetch_text("https://example.com/ev", client=fake_client())
    assert text is not None
    assert "electric vehicles" in text
    assert "Copyright" not in text  # boilerplate removed


def test_skips_pdf_without_downloading():
    def explode(request):
        raise AssertionError("PDF should not be requested")

    client = httpx.Client(transport=httpx.MockTransport(explode))
    assert fetch_text("https://example.com/report.PDF?x=1", client=client) is None


def test_non_html_returns_none():
    assert fetch_text("https://example.com/data", client=fake_client(content_type="application/json")) is None


def test_http_error_returns_none():
    assert fetch_text("https://example.com/missing", client=fake_client(status=404)) is None


def test_network_error_returns_none():
    def fail(request):
        raise httpx.ConnectError("no route to host")

    client = httpx.Client(transport=httpx.MockTransport(fail))
    assert fetch_text("https://dead.example.com", client=client) is None


def test_too_little_text_returns_none():
    tiny = "<html><body><article><p>Please accept cookies.</p></article></body></html>"
    assert fetch_text("https://example.com/cookie", client=fake_client(body=tiny)) is None
