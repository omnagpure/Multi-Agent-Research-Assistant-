"""Tests for chunking and TF-IDF ranking (pure Python, no network)."""

import pytest

from app.tools.retrieval import chunk_text, limit_per_source, rank_passages


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_chunk_sizes_and_overlap():
    chunks = chunk_text(words(400), size=150, overlap=30)
    assert all(len(c.split()) <= 150 for c in chunks)
    assert len(chunks[0].split()) == 150
    # the last 30 words of chunk 1 are the first 30 words of chunk 2
    assert chunks[0].split()[-30:] == chunks[1].split()[:30]
    # nothing is lost: the last word of the text is in the last chunk
    assert chunks[-1].split()[-1] == "w399"


def test_exact_chunk_count():
    # 400 words, step 120: chunks start at 0, 120, 240 (240+150=390 < 400), 360 -> 4 chunks
    assert len(chunk_text(words(400), size=150, overlap=30)) == 4


def test_short_text_is_one_chunk():
    assert chunk_text(words(50)) == [words(50)]


def test_empty_text():
    assert chunk_text("   ") == []


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        chunk_text(words(10), size=10, overlap=10)


def test_relevant_passage_ranks_first():
    passages = [
        {"source_id": 1, "text": "The cricket match was played in Mumbai under bright lights."},
        {"source_id": 2, "text": "Electric vehicles increase evening peak demand on the power grid."},
        {"source_id": 3, "text": "A recipe for paneer butter masala with fresh cream."},
    ]
    ranked = rank_passages("How do electric vehicles affect the power grid?", passages, top_k=3)
    assert ranked[0]["source_id"] == 2
    assert ranked[0]["score"] > 0
    # unrelated passages share no words with the query, so they are dropped
    assert len(ranked) == 1


def test_top_k_limits_results_and_keeps_order():
    passages = [{"source_id": i, "text": f"solar power india {'solar ' * i}"} for i in range(1, 6)]
    ranked = rank_passages("solar power", passages, top_k=2)
    assert len(ranked) == 2
    assert ranked[0]["score"] >= ranked[1]["score"]


def test_limit_per_source_spreads_slots():
    ranked = [{"url": "a", "text": "a1"}, {"url": "a", "text": "a2"}, {"url": "a", "text": "a3"},
              {"url": "b", "text": "b1"}]
    picked = limit_per_source(ranked, top_k=3, max_per_source=2)
    assert [p["text"] for p in picked] == ["a1", "a2", "b1"]  # a3 gave way to source b


def test_limit_per_source_fills_up_when_only_one_source():
    ranked = [{"url": "a", "text": f"a{i}"} for i in range(5)]
    picked = limit_per_source(ranked, top_k=3, max_per_source=2)
    assert [p["text"] for p in picked] == ["a0", "a1", "a2"]


def test_rank_handles_empty_input():
    assert rank_passages("anything", []) == []
    assert rank_passages("anything", [{"source_id": 1, "text": "the and of"}]) == []
