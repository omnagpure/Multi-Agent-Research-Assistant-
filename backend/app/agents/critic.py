"""Critic agent: fact-checks the draft in two layers.

1. Rule-based checks (plain Python, no LLM): fake citation numbers, uncited
   sentences with numbers, missing sections. Cheap, exact and never hallucinate.
2. LLM check: does each cited passage really support its claim? This needs
   language understanding, which rules can't do.
"""

import logging
import re

from app.prompts import CRITIC_SYSTEM, critic_user, format_passages
from app.state import ResearchState, make_event

logger = logging.getLogger(__name__)

CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")             # [3] or [1, 4]
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])|(?<=\])\s+(?=[A-Z])")
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")            # "- ", "* ", "1. "
NUMBER = re.compile(r"(?<![A-Za-z])\d")    # a real number, not the 2 in a name like "V2G"
# Sentences about the sources themselves ("the sources do not give a 2030 forecast")
# are honest statements of a gap, not facts that need a citation.
ABOUT_SOURCES = re.compile(r"\b(sources?|passages?)\b", re.IGNORECASE)
MAX_ISSUES = 5  # keeps the Writer's revision prompt small and focused on the worst problems
CRITIC_REASONING = "medium"


def find_citations(text: str) -> list[int]:
    """All citation numbers in the text, e.g. 'a [1] b [2, 3]' -> [1, 2, 3]."""
    return [int(n) for group in CITATION.findall(text) for n in re.split(r"\s*,\s*", group)]


def split_sentences(draft: str) -> list[str]:
    """The report's sentences, skipping headings and list markers. Also used by the evaluation."""
    sentences = []
    for line in draft.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        sentences += [s.strip() for s in SENTENCE_END.split(LIST_MARKER.sub("", line)) if s.strip()]
    return sentences


def has_citation(sentence: str) -> bool:
    return bool(CITATION.search(sentence))


def uncited_number_sentences(draft: str) -> list[str]:
    """Sentences that contain a digit (a statistic, year, amount...) but no citation."""
    return [
        s for s in split_sentences(draft)
        if not has_citation(s) and not ABOUT_SOURCES.search(s) and NUMBER.search(s)
    ]


def rule_check(draft: str, source_ids: list[int]) -> list[str]:
    """Layer 1: problems we can detect exactly, without an LLM."""
    if not draft.strip():
        return ["The draft is empty."]
    issues = []
    headings = [line[3:].strip().lower() for line in draft.splitlines() if line.startswith("## ")]
    for required in ("summary", "conclusion"):
        if required not in headings:
            issues.append(f"Missing the '## {required.title()}' section.")
    if len([h for h in headings if h not in ("summary", "conclusion")]) == 0:
        issues.append("Missing the sections that answer the sub-questions.")

    cited = find_citations(draft)
    if not cited:
        issues.append("The draft has no citations at all.")
    for n in sorted(set(cited) - set(source_ids)):
        issues.append(f"Citation [{n}] does not match any source; only use the numbers given.")
    for sentence in uncited_number_sentences(draft)[:3]:  # leave room in MAX_ISSUES for LLM issues
        issues.append(f'This sentence states a fact with a number but has no citation: "{sentence[:150]}"')
    return issues


def llm_check(llm, passages_text: str, draft: str) -> tuple[list[str], list[str]] | None:
    """Layer 2: the LLM compares claims with their cited passages.

    Returns (major, minor) issues, or None if the LLM gave a bad reply.
    Only major issues (wrong, unsupported or invented claims) block approval:
    a strict model always finds some small quibble, and sending the draft back
    for those just burns tokens without making it more accurate.
    """
    try:
        # Fact-checking is the hardest job in the pipeline, so the Critic gets more
        # thinking time than the other agents ("medium" instead of the default "low").
        data = llm.chat_json(CRITIC_SYSTEM, critic_user(passages_text, draft), reasoning_effort=CRITIC_REASONING)
    except ValueError as exc:
        logger.warning("Critic LLM returned bad JSON: %s", exc)
        return None
    raw = data.get("issues")
    major, minor = [], []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict):
            text = str(item.get("problem", "")).strip()
            is_minor = str(item.get("severity", "major")).strip().lower() == "minor"
        else:  # a plain string: we can't tell how serious it is, so treat it as major
            text, is_minor = str(item).strip(), False
        if text:
            (minor if is_minor else major).append(text)
    return major, minor


def run_critic(state: ResearchState, llm, max_revisions: int) -> dict:
    draft = state["draft"]
    rule_issues = rule_check(draft, [s["id"] for s in state["sources"]])
    checked = llm_check(llm, format_passages(state["notes"]), draft)
    llm_issues, minor_issues = checked if checked is not None else ([], [])

    issues = (rule_issues + llm_issues)[:MAX_ISSUES]
    approved = not issues

    found = f"Found {len(issues)} issue{'s' if len(issues) != 1 else ''}"
    if approved:
        message = "Approved the draft" + (f" ({len(minor_issues)} minor notes)" if minor_issues else "")
    elif state["revision_count"] >= max_revisions:
        message = f"{found}; revision limit ({max_revisions}) reached, finishing with this draft"
    else:
        message = f"{found} → sending back to the Writer"

    data = {
        "approved": approved,
        "issues": issues,
        "rule_issues": len(rule_issues),
        "llm_issues": len(llm_issues),
        "minor_issues": minor_issues,  # shown, but don't block approval
        "llm_checked": checked is not None,  # False = LLM reply unusable, only rules applied
    }
    return {"critique": {"approved": approved, "issues": issues}, "events": [make_event("critic", message, data)]}
