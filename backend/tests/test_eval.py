"""Tests for the evaluation metrics, using the fake graph (no API calls)."""

from app.graph import build_graph
from eval.run_eval import (citation_coverage, citation_validity, evaluate_run, load_topics,
                           run_topic, summarize, to_markdown, EVAL_DIR)
from tests.fakes import APPROVE, GOOD_DRAFT, REJECT, FakeLLM, fake_fetch, fake_search

META = {"date": "2026-12-17", "model": "fake", "reasoning": "low", "max_revisions": 2, "max_pages": 10}


def test_coverage_counts_sentences_with_citations():
    draft = "## Summary\nSolar grew [1]. Wind grew too. Hydro fell [2].\n\n## Conclusion\nThe end."
    assert citation_coverage(draft) == 2 / 4  # headings don't count; 2 of 4 sentences cited
    assert citation_coverage(GOOD_DRAFT) == 1.0
    assert citation_coverage("") == 0.0


def test_validity_counts_fake_citation_numbers():
    assert citation_validity("A [1]. B [2]. C [9].", [1, 2]) == 2 / 3
    assert citation_validity("No citations here.", [1]) == 0.0


def run_fake(verdicts):
    graph = build_graph(llm=FakeLLM(verdicts=verdicts), search_fn=fake_search, fetch_fn=fake_fetch,
                        max_revisions=2, max_pages=10)
    return run_topic(graph, "Solar power in India")


def test_evaluate_run_after_one_revision():
    state, seconds = run_fake([REJECT, APPROVE])
    row = evaluate_run("Solar power in India", state, seconds)
    assert row["first_draft_approved"] is False
    assert row["final_approved"] is True
    assert row["revisions"] == 1
    assert row["coverage"] == 1.0 and row["validity"] == 1.0
    assert row["cited_sources"] == 2
    assert row["llm_calls"] == 5  # planner + 2 writer + 2 critic


def test_summary_ignores_failed_runs_and_markdown_lists_them():
    state, seconds = run_fake([APPROVE])
    rows = [evaluate_run("Solar", state, seconds), {"topic": "Broken topic", "ok": False, "error": "QuotaExhaustedError"}]
    summary = summarize(rows)
    assert summary["runs"] == 2 and summary["finished"] == 1
    assert summary["first_draft_approved"] == 1.0
    md = to_markdown(rows, summary, META)
    assert "1 of 2" in md
    assert "| Broken topic | failed: QuotaExhaustedError" in md


def test_topics_file_has_ten_topics():
    topics = load_topics(EVAL_DIR / "topics.txt")
    assert len(topics) == 10
    assert all(5 <= len(t) <= 200 for t in topics)  # same limits the API enforces
