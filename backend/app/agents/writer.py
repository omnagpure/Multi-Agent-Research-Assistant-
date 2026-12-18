"""Writer agent: writes the markdown report from the Researcher's passages, with [n] citations."""

import re

from app.prompts import WRITER_SYSTEM, format_passages, writer_revision_user, writer_user
from app.state import ResearchState, make_event


def _strip_fences(text: str) -> str:
    """Models sometimes wrap markdown in ```markdown fences; remove them."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else ""
        cleaned = cleaned.removesuffix("```").strip()
    return cleaned


# gpt-oss models sometimes cite as 【3】 or 【3†L1-L4】 instead of [3]
_FANCY_CITATION = re.compile(r"\u3010\s*(\d+(?:\s*,\s*\d+)*)[^\u3011]*\u3011")


def _normalize_citations(text: str) -> str:
    """Turn 【3】-style citations into plain [3] so the Critic and the UI can read them."""
    return _FANCY_CITATION.sub(r"[\1]", text)


def run_writer(state: ResearchState, llm) -> dict:
    """Write the first draft, or rewrite it using the Critic's issues on a revision."""
    base = writer_user(state["topic"], state["sub_questions"], format_passages(state["notes"]))

    # The graph only sends us back here after the Critic rejected a draft,
    # so an existing draft means this is a revision.
    is_revision = bool(state["draft"])
    if is_revision:
        issues = state["critique"].get("issues", [])
        user = writer_revision_user(base, state["draft"], issues)
        revision_count = state["revision_count"] + 1
        message = f"Revising the draft (revision {revision_count}) to fix {len(issues)} issues"
    else:
        user = base
        revision_count = state["revision_count"]
        message = "Wrote the first draft"

    draft = _normalize_citations(_strip_fences(llm.chat(WRITER_SYSTEM, user)))
    return {
        "draft": draft,
        "revision_count": revision_count,
        "events": [make_event("writer", message, {"words": len(draft.split()), "revision": revision_count})],
    }
