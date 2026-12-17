"""Tests for the full LangGraph run, especially the Critic -> Writer revision loop."""

from app.graph import build_graph, build_markdown, cited_sources, route_after_critic
from app.prompts import WRITER_SYSTEM
from app.state import initial_state
from tests.fakes import APPROVE, REJECT, FakeLLM, fake_fetch, fake_search


def run(llm: FakeLLM, max_revisions: int = 2) -> dict:
    graph = build_graph(llm=llm, search_fn=fake_search, fetch_fn=fake_fetch,
                        max_revisions=max_revisions, max_pages=10)
    return graph.invoke(initial_state("Solar power in India"))


def test_approved_first_time_needs_no_revision():
    llm = FakeLLM(verdicts=[APPROVE])
    final = run(llm)
    assert final["revision_count"] == 0
    assert final["critique"]["approved"] is True
    assert [e["agent"] for e in final["events"]] == ["planner", "researcher", "writer", "critic"]


def test_rejected_once_then_approved():
    llm = FakeLLM(verdicts=[REJECT, APPROVE])
    final = run(llm)
    assert final["revision_count"] == 1
    assert final["critique"]["approved"] is True
    assert llm.count(WRITER_SYSTEM) == 2
    assert [e["agent"] for e in final["events"]] == [
        "planner", "researcher", "writer", "critic", "writer", "critic"]


def test_always_rejecting_critic_stops_at_max_revisions():
    llm = FakeLLM(verdicts=[REJECT])  # rejects forever
    final = run(llm, max_revisions=2)
    assert final["revision_count"] == 2
    assert final["critique"]["approved"] is False
    assert llm.count(WRITER_SYSTEM) == 3  # first draft + 2 revisions
    assert "revision limit" in final["events"][-1]["message"]


def test_route_after_critic():
    assert route_after_critic({"critique": APPROVE, "revision_count": 0}, 2) == "end"
    assert route_after_critic({"critique": REJECT, "revision_count": 1}, 2) == "revise"
    assert route_after_critic({"critique": REJECT, "revision_count": 2}, 2) == "end"


def test_markdown_lists_only_cited_sources():
    sources = [{"id": 1, "url": "https://a.com", "title": "A"},
               {"id": 2, "url": "https://b.com", "title": "B"},
               {"id": 3, "url": "https://c.com", "title": "C"}]
    used = cited_sources("Fact one [1]. Fact three [3].", sources)
    assert [s["id"] for s in used] == [1, 3]
    md = build_markdown("Topic", "Fact one [1].", used)
    assert md.startswith("# Topic") and "1. [A](https://a.com)" in md
