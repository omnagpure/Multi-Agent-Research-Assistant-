"""Tests for web_search with fake search backends (no network)."""

import pytest

from app.config import Settings
from app.tools import search


def fake_results(n: int) -> list[dict]:
    return [{"title": f"T{i}", "url": f"https://site{i}.com", "snippet": f"S{i}"} for i in range(n)]


def broken_ddg(q, k):
    raise RuntimeError("rate limited")


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Every test starts with DuckDuckGo un-paused and can never call the real Tavily."""
    monkeypatch.setattr(search, "_ddg_paused_until", 0.0)
    monkeypatch.setattr(search, "_search_tavily", lambda q, k: pytest.fail("real Tavily called"))
    monkeypatch.setattr(search, "settings", Settings(tavily_api_key=""))


def with_tavily(monkeypatch, results):
    calls = []

    def fake_tavily(q, k):
        calls.append(q)
        return results

    monkeypatch.setattr(search, "_search_tavily", fake_tavily)
    monkeypatch.setattr(search, "settings", Settings(tavily_api_key="fake-key"))
    return calls


def test_uses_duckduckgo_when_it_works(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: fake_results(5))
    results = search.web_search("query", k=3)
    assert len(results) == 3
    assert set(results[0]) == {"title", "url", "snippet"}


def test_falls_back_to_tavily_when_ddg_fails(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", broken_ddg)
    with_tavily(monkeypatch, fake_results(2))
    assert len(search.web_search("query")) == 2


def test_ddg_is_paused_after_a_failure(monkeypatch):
    ddg_calls = []

    def counting_broken_ddg(q, k):
        ddg_calls.append(q)
        raise RuntimeError("blocked")

    monkeypatch.setattr(search, "_search_ddg", counting_broken_ddg)
    tavily_calls = with_tavily(monkeypatch, fake_results(2))

    search.web_search("first")
    search.web_search("second")
    search.web_search("third")
    assert ddg_calls == ["first"]  # tried once, then skipped while paused
    assert tavily_calls == ["first", "second", "third"]


def test_ddg_is_tried_again_after_the_pause(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", broken_ddg)
    with_tavily(monkeypatch, fake_results(1))
    search.web_search("first")

    monkeypatch.setattr(search, "_ddg_paused_until", 0.0)  # pretend 10 minutes have passed
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: fake_results(3))
    assert len(search.web_search("later", k=3)) == 3


def test_ddg_is_never_paused_without_a_fallback(monkeypatch):
    calls = []

    def counting_broken_ddg(q, k):
        calls.append(q)
        raise RuntimeError("blocked")

    monkeypatch.setattr(search, "_search_ddg", counting_broken_ddg)
    assert search.web_search("one") == []
    assert search.web_search("two") == []
    assert calls == ["one", "two"]  # DuckDuckGo is the only option, so keep trying it


def test_returns_empty_list_when_everything_fails(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: [])
    assert search.web_search("query") == []


def test_drops_results_without_url(monkeypatch):
    results = fake_results(2) + [{"title": "bad", "url": "", "snippet": ""}]
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: results)
    assert [r["title"] for r in search.web_search("query", k=5)] == ["T0", "T1"]
