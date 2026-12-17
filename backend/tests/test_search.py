"""Tests for web_search with fake search backends (no network)."""

from app.config import Settings
from app.tools import search


def fake_results(n: int) -> list[dict]:
    return [{"title": f"T{i}", "url": f"https://site{i}.com", "snippet": f"S{i}"} for i in range(n)]


def test_uses_duckduckgo_when_it_works(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: fake_results(5))
    results = search.web_search("query", k=3)
    assert len(results) == 3
    assert set(results[0]) == {"title", "url", "snippet"}


def test_falls_back_to_tavily_when_ddg_fails(monkeypatch):
    def broken_ddg(q, k):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(search, "_search_ddg", broken_ddg)
    monkeypatch.setattr(search, "_search_tavily", lambda q, k: fake_results(2))
    monkeypatch.setattr(search, "settings", Settings(tavily_api_key="fake-key"))
    assert len(search.web_search("query")) == 2


def test_returns_empty_list_when_everything_fails(monkeypatch):
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: [])
    monkeypatch.setattr(search, "settings", Settings(tavily_api_key=""))
    assert search.web_search("query") == []


def test_drops_results_without_url(monkeypatch):
    results = fake_results(2) + [{"title": "bad", "url": "", "snippet": ""}]
    monkeypatch.setattr(search, "_search_ddg", lambda q, k: results)
    assert [r["title"] for r in search.web_search("query", k=5)] == ["T0", "T1"]
