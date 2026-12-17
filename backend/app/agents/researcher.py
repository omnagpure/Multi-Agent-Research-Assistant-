"""Researcher agent: search -> fetch pages -> chunk -> rank with TF-IDF. Uses no LLM.

search_fn and fetch_fn are passed in (instead of imported) so tests can use fakes.
"""

from concurrent.futures import ThreadPoolExecutor

from app.state import ResearchState, make_event
from app.tools.retrieval import chunk_text, limit_per_source, rank_passages

RESULTS_PER_QUESTION = 3
PASSAGES_PER_QUESTION = 3
MAX_PASSAGES_PER_SOURCE = 2  # so one long page can't fill every slot


def run_researcher(state: ResearchState, search_fn, fetch_fn, max_pages: int) -> dict:
    sources: list[dict] = []           # [{"id", "url", "title"}], in order of first use
    id_by_url: dict[str, int] = {}
    page_text: dict[str, str | None] = {}  # url -> text, or None if it couldn't be used
    notes: list[dict] = []

    def source_id(url: str, title: str) -> int:
        """Give each URL one global id, the first time a passage from it is kept."""
        if url not in id_by_url:
            id_by_url[url] = len(sources) + 1
            sources.append({"id": id_by_url[url], "url": url, "title": title or url})
        return id_by_url[url]

    for question in state["sub_questions"]:
        results = search_fn(question, k=RESULTS_PER_QUESTION)

        # Fetch only URLs we haven't tried yet, within the page budget. Pages are
        # downloaded in parallel because most of the time is spent waiting on the network.
        new_urls = list(dict.fromkeys(r["url"] for r in results if r["url"] not in page_text))
        to_fetch = new_urls[: max(max_pages - len(page_text), 0)]
        with ThreadPoolExecutor(max_workers=RESULTS_PER_QUESTION) as pool:
            for url, text in zip(to_fetch, pool.map(fetch_fn, to_fetch)):
                page_text[url] = text

        candidates = [
            {"url": r["url"], "title": r["title"], "text": chunk}
            for r in results
            if page_text.get(r["url"])
            for chunk in chunk_text(page_text[r["url"]])
        ]
        if not candidates:
            # No page could be read: fall back to the search snippets so the run never comes back empty.
            candidates = [
                {"url": r["url"], "title": r["title"], "text": r["snippet"]}
                for r in results
                if r["snippet"]
            ]

        ranked = rank_passages(question, candidates, top_k=len(candidates))
        top = limit_per_source(ranked, PASSAGES_PER_QUESTION, MAX_PASSAGES_PER_SOURCE)
        if not top:  # nothing shared words with the question; keep the first few anyway
            top = candidates[:PASSAGES_PER_QUESTION]

        notes.append({
            "sub_question": question,
            "passages": [
                {"source_id": source_id(p["url"], p["title"]), "text": p["text"], "score": p.get("score", 0.0)}
                for p in top
            ],
        })

    pages_read = sum(1 for text in page_text.values() if text)
    passage_count = sum(len(n["passages"]) for n in notes)
    message = f"Read {pages_read} of {len(page_text)} pages, kept {passage_count} passages from {len(sources)} sources"
    return {
        "sources": sources,
        "notes": notes,
        "events": [make_event("researcher", message, {"sources": sources, "pages_read": pages_read})],
    }
