"""Tests for the FastAPI app with a fake graph (no network, no API key)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.graph import build_graph
from app.llm import QuotaExhaustedError
from app.main import RateLimiter, app, get_graph, get_limiter
from tests.fakes import APPROVE, REJECT, FakeLLM, fake_fetch, fake_search

TOPIC = {"topic": "Solar power in India"}


def fake_graph(llm: FakeLLM):
    return build_graph(llm=llm, search_fn=fake_search, fetch_fn=fake_fetch, max_revisions=2, max_pages=10)


@pytest.fixture
def client():
    """A test client with a fresh, generous rate limiter; each test sets its own graph."""
    app.dependency_overrides[get_limiter] = lambda: RateLimiter(limit=100, window=600)
    yield TestClient(app)
    app.dependency_overrides.clear()


def use_graph(graph):
    app.dependency_overrides[get_graph] = lambda: graph


def read_events(response) -> list[dict]:
    """Parse the SSE body: every 'data: {...}' line is one event."""
    return [json.loads(line[len("data: "):]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_stream_events_in_order(client):
    use_graph(fake_graph(FakeLLM(verdicts=[REJECT, APPROVE])))
    response = client.post("/api/research", json=TOPIC)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = read_events(response)
    steps = [(e["type"], e.get("agent")) for e in events]
    assert steps == [
        ("status", "planner"), ("agent", "planner"),
        ("status", "researcher"), ("agent", "researcher"),
        ("status", "writer"), ("agent", "writer"),
        ("status", "critic"), ("agent", "critic"),      # rejects
        ("status", "writer"), ("agent", "writer"),      # revision
        ("status", "critic"), ("agent", "critic"),      # approves
        ("result", None),
    ]
    writer_statuses = [e["message"] for e in events if e["type"] == "status" and e["agent"] == "writer"]
    assert writer_statuses[0].startswith("Writing") and writer_statuses[1].startswith("Revising")

    result = events[-1]
    assert result["revisions"] == 1 and result["approved"] is True
    assert [s["id"] for s in result["sources"]] == [1, 2]
    assert result["markdown"].startswith("# Solar power in India")


def test_topic_validation(client):
    assert client.post("/api/research", json={"topic": "abc"}).status_code == 422
    assert client.post("/api/research", json={"topic": "x" * 201}).status_code == 422
    assert client.post("/api/research", json={"topic": "    hi     "}).status_code == 422  # spaces don't count


def test_rate_limit(client):
    use_graph(fake_graph(FakeLLM()))
    limiter = RateLimiter(limit=2, window=600)
    app.dependency_overrides[get_limiter] = lambda: limiter
    assert client.post("/api/research", json=TOPIC).status_code == 200
    assert client.post("/api/research", json=TOPIC).status_code == 200
    blocked = client.post("/api/research", json=TOPIC)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_error_becomes_error_event(client):
    llm = FakeLLM(drafts=[QuotaExhaustedError("daily quota used")])
    use_graph(fake_graph(llm))
    events = read_events(client.post("/api/research", json=TOPIC))
    assert events[-1]["type"] == "error"
    assert "quota" in events[-1]["message"].lower()
    assert "daily quota used" not in events[-1]["message"]  # internal details stay in the log


def test_rate_limiter_window():
    limiter = RateLimiter(limit=1, window=600)
    assert limiter.check("1.2.3.4") == 0
    assert limiter.check("1.2.3.4") > 0       # second run in the window is blocked
    assert limiter.check("5.6.7.8") == 0       # other visitors are not affected
