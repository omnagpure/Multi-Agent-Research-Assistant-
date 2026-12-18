"""Evaluate citation quality on real topics, using the real Groq and search APIs.

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m eval.run_eval            # all topics in eval/topics.txt
    .\\.venv\\Scripts\\python.exe -m eval.run_eval --limit 3  # only the first 3

Writes eval/results.md (the table), eval/results.json (raw numbers) and every
final report to eval/reports/. Only numbers this script measured are written:
a topic that fails is reported as failed, never estimated.

Metrics (per report):
- citation coverage: % of report sentences that contain at least one [n] citation
- citation validity: % of [n] citations whose n is a real source of that run
- first-draft approval: did the Critic approve the very first draft?
- final approval: did the Critic approve the final draft (after any revisions)?
- revisions, cited sources, LLM calls and run time
"""

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

from app.agents.critic import find_citations, has_citation, split_sentences
from app.config import settings
from app.graph import build_graph, build_markdown, cited_sources
from app.state import initial_state

EVAL_DIR = Path(__file__).resolve().parent
REQUESTS_PER_RUN = 7  # worst case: planner + 3 writer + 3 critic calls


# ---------------------------------------------------------------- metrics (pure functions, unit-tested)

def citation_coverage(draft: str) -> float:
    """Share of sentences with a citation, 0-1. Strict: every sentence counts, even summary ones."""
    sentences = split_sentences(draft)
    if not sentences:
        return 0.0
    return sum(has_citation(s) for s in sentences) / len(sentences)


def citation_validity(draft: str, source_ids: list[int]) -> float:
    """Share of citation numbers that point to a real source, 0-1. A report with no citations scores 0."""
    cited = find_citations(draft)
    if not cited:
        return 0.0
    valid = set(source_ids)
    return sum(n in valid for n in cited) / len(cited)


def evaluate_run(topic: str, state: dict, seconds: float) -> dict:
    """All metrics for one finished run."""
    critic_events = [e for e in state["events"] if e["agent"] == "critic"]
    draft = state["draft"]
    return {
        "topic": topic,
        "ok": True,
        "coverage": round(citation_coverage(draft), 3),
        "validity": round(citation_validity(draft, [s["id"] for s in state["sources"]]), 3),
        "first_draft_approved": bool(critic_events and critic_events[0]["data"].get("approved")),
        "final_approved": bool(state["critique"].get("approved")),
        "revisions": state["revision_count"],
        "cited_sources": len(cited_sources(draft, state["sources"])),
        "found_sources": len(state["sources"]),
        "llm_calls": sum(1 for e in state["events"] if e["agent"] in ("planner", "writer", "critic")),
        "seconds": round(seconds, 1),
        "words": len(draft.split()),
        # What the Critic said each round, so rejections can be inspected later
        "critic_rounds": [
            {"issues": e["data"].get("issues", []), "minor": e["data"].get("minor_issues", [])}
            for e in critic_events
        ],
    }


def summarize(rows: list[dict]) -> dict:
    """Averages over the runs that finished."""
    done = [r for r in rows if r["ok"]]
    if not done:
        return {"runs": len(rows), "finished": 0}

    def avg(key: str) -> float:
        return sum(float(r[key]) for r in done) / len(done)

    return {
        "runs": len(rows),
        "finished": len(done),
        "coverage": round(avg("coverage"), 3),
        "validity": round(avg("validity"), 3),
        "first_draft_approved": round(avg("first_draft_approved"), 3),
        "final_approved": round(avg("final_approved"), 3),
        "revisions": round(avg("revisions"), 2),
        "cited_sources": round(avg("cited_sources"), 1),
        "llm_calls": round(avg("llm_calls"), 1),
        "seconds": round(avg("seconds"), 1),
    }


# ---------------------------------------------------------------- report

def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def to_markdown(rows: list[dict], summary: dict, meta: dict) -> str:
    lines = [
        "# Evaluation results",
        "",
        f"Measured on {meta['date']} with `{meta['model']}` (reasoning effort `{meta['reasoning']}`), "
        f"MAX_REVISIONS={meta['max_revisions']}, MAX_PAGES={meta['max_pages']}. "
        "Produced by `eval/run_eval.py`; every number below was measured by that script.",
        "",
        "## Summary",
        "",
        f"Runs finished: **{summary['finished']} of {summary['runs']}**",
        "",
    ]
    if summary["finished"]:
        lines += [
            "| Metric | Value |",
            "|---|---|",
            f"| Citation coverage (sentences with a citation) | {pct(summary['coverage'])} |",
            f"| Citation validity (citations pointing to a real source) | {pct(summary['validity'])} |",
            f"| Critic approved the first draft | {pct(summary['first_draft_approved'])} |",
            f"| Critic approved the final draft | {pct(summary['final_approved'])} |",
            f"| Average revisions | {summary['revisions']} |",
            f"| Average cited sources per report | {summary['cited_sources']} |",
            f"| Average LLM calls per report | {summary['llm_calls']} |",
            f"| Average run time | {summary['seconds']} s |",
            "",
        ]
    lines += [
        "## Per topic",
        "",
        "| Topic | Coverage | Validity | 1st draft approved | Final approved | Revisions | Sources | Time |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if r["ok"]:
            lines.append(
                f"| {r['topic']} | {pct(r['coverage'])} | {pct(r['validity'])} | "
                f"{'yes' if r['first_draft_approved'] else 'no'} | {'yes' if r['final_approved'] else 'no'} | "
                f"{r['revisions']} | {r['cited_sources']} | {r['seconds']} s |"
            )
        else:
            lines.append(f"| {r['topic']} | failed: {r['error']} | | | | | | |")
    lines += [
        "",
        "## How the metrics are defined",
        "",
        "- **Citation coverage:** sentences containing at least one `[n]`, divided by all sentences "
        "in the report (headings excluded). Strict: summary and conclusion sentences count too.",
        "- **Citation validity:** `[n]` citations whose number matches a source found in that run, "
        "divided by all citations.",
        "- **Approval:** the Critic approves only when both its rule checks and its LLM fact-check find no issues.",
        "- **LLM calls:** Planner + Writer + Critic steps in the run (a rare Planner retry is not counted).",
        "- **Time** includes waiting on Groq's free-tier rate limit (8,000 tokens/minute).",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- running

def load_topics(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def run_topic(graph, topic: str) -> tuple[dict, float]:
    start = time.time()
    state = graph.invoke(initial_state(topic))
    return state, time.time() - start


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def remaining_requests() -> int | None:
    """Groq requests left today (read from the rate-limit headers; costs one tiny request)."""
    from app.llm import get_llm

    if settings.llm_provider != "groq":
        return None  # only Groq reports the daily quota in response headers
    llm = get_llm()
    raw = llm.client.chat.completions.with_raw_response.create(
        model=llm.model, messages=[{"role": "user", "content": "hi"}], max_tokens=1
    )
    value = raw.headers.get("x-ratelimit-remaining-requests")
    return int(value) if value and value.isdigit() else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="only run the first N topics")
    parser.add_argument("--force", action="store_true", help="run even if today's Groq quota looks too small")
    args = parser.parse_args()

    topics = load_topics(EVAL_DIR / "topics.txt")[: args.limit]
    needed = len(topics) * REQUESTS_PER_RUN
    left = remaining_requests()
    print(f"{len(topics)} topics, up to {needed} {settings.llm_provider} requests needed"
          + (f"; {left} left today." if left is not None else "."))
    if left is not None and left < needed and not args.force:
        sys.exit("Not enough quota for a complete run. Use --limit N, wait for the reset, or pass --force.")

    graph = build_graph()
    reports_dir = EVAL_DIR / "reports"
    reports_dir.mkdir(exist_ok=True)
    meta = {
        "date": date.today().isoformat(),
        "model": settings.llm_model,
        "reasoning": settings.llm_reasoning_effort or "default",
        "max_revisions": settings.max_revisions,
        "max_pages": settings.max_pages,
    }
    rows = []
    try:
        for i, topic in enumerate(topics, start=1):
            print(f"[{i}/{len(topics)}] {topic} ...", flush=True)
            try:
                state, seconds = run_topic(graph, topic)
            except Exception as exc:  # record the failure honestly and keep going
                rows.append({"topic": topic, "ok": False, "error": type(exc).__name__, "detail": str(exc)[:300]})
                print(f"    failed: {type(exc).__name__}: {exc}")
                save_results(rows, meta)
                continue
            row = evaluate_run(topic, state, seconds)
            rows.append(row)
            sources = cited_sources(state["draft"], state["sources"])
            (reports_dir / f"{slug(topic)}.md").write_text(build_markdown(topic, state["draft"], sources), encoding="utf-8")
            print(f"    coverage {pct(row['coverage'])}, validity {pct(row['validity'])}, "
                  f"revisions {row['revisions']}, approved {row['final_approved']}, {row['seconds']} s")
            save_results(rows, meta)  # save after every topic, so stopping early loses nothing
    except KeyboardInterrupt:
        print("\nStopped early; keeping the topics that finished.")

    if not rows:
        print("No topics finished; nothing saved.")
        return
    summary = save_results(rows, meta)
    print(f"\nSaved eval/results.md: {summary['finished']} of {summary['runs']} runs finished.")


def save_results(rows: list[dict], meta: dict) -> dict:
    """Write results.md and results.json for the runs so far; return the summary."""
    summary = summarize(rows)
    (EVAL_DIR / "results.md").write_text(to_markdown(rows, summary, meta), encoding="utf-8")
    (EVAL_DIR / "results.json").write_text(json.dumps({"meta": meta, "summary": summary, "runs": rows}, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    main()
