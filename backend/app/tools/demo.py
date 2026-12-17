"""Phase 2 demo: search a question, read the pages, print the top 3 passages.

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m app.tools.demo "How do heat pumps work?"
"""

import sys
import textwrap

from app.tools.fetch import fetch_text
from app.tools.retrieval import chunk_text, rank_passages
from app.tools.search import web_search


def main(question: str) -> None:
    print(f"Question: {question}\n")
    results = web_search(question, k=3)
    if not results:
        print("No search results (DuckDuckGo may be rate-limiting; try again in a minute).")
        return

    passages = []
    for source_id, result in enumerate(results, start=1):
        text = fetch_text(result["url"])
        status = f"{len(text.split())} words" if text else "skipped (failed / PDF / too short)"
        print(f"[{source_id}] {result['title']}\n    {result['url']}\n    -> {status}")
        if text:
            passages += [{"source_id": source_id, "text": chunk} for chunk in chunk_text(text)]

    print(f"\n{len(passages)} passages total. Top 3 by TF-IDF similarity:\n")
    for p in rank_passages(question, passages, top_k=3):
        print(f"--- source [{p['source_id']}], score {p['score']} ---")
        print(textwrap.fill(p["text"][:600] + " ...", width=100), "\n")


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "How do heat pumps work?")
