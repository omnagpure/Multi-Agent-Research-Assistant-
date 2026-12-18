"""Every prompt the agents send to the LLM, kept in one place so they are easy to read and tune."""

# ---------------------------------------------------------------- Planner

PLANNER_SYSTEM = """You are a research planner. Split the user's research topic into 3 to 5 \
focused sub-questions that together cover the topic. Each sub-question must be specific \
enough to answer with a web search, and they must not overlap.

Reply ONLY with JSON in exactly this shape:
{"sub_questions": ["...", "...", "..."]}"""


def planner_user(topic: str) -> str:
    return f"Research topic: {topic}"


# ---------------------------------------------------------------- Writer

WRITER_SYSTEM = """You are a research writer. Write a short, factual report in markdown \
using ONLY the numbered source passages you are given. Do not use outside knowledge.

Citation rules:
- Put the source number in square brackets right after each claim, before the full stop: \
"Demand rose 20% in 2024 [3]."
- Every sentence that states a fact, number or date MUST have at least one citation.
- Cite several sources like this: [1][4]. Only use numbers that appear in the passages.
- If the passages do not answer a sub-question, say the sources found were limited. Never invent facts.

Structure (use these exact markdown headings):
## Summary
(2-3 sentences)
## <one heading per sub-question, written as a short title>
(a short paragraph each)
## Conclusion
(2-3 sentences)

Do NOT add a title, a sources list or a references section. Aim for 350-550 words. \
Output only the markdown report."""


def writer_user(topic: str, sub_questions: list[str], passages_text: str) -> str:
    questions = "\n".join(f"- {q}" for q in sub_questions)
    return f"Topic: {topic}\n\nSub-questions:\n{questions}\n\nSource passages:\n{passages_text}"


def writer_revision_user(base: str, previous_draft: str, issues: list[str]) -> str:
    """The Writer prompt on a revision: the original material plus the Critic's feedback."""
    issue_list = "\n".join(f"- {issue}" for issue in issues)
    return (
        f"{base}\n\nYour previous draft:\n{previous_draft}\n\n"
        f"A fact-checker found these problems:\n{issue_list}\n\n"
        "Rewrite the full report fixing every problem. Remove or correct any claim "
        "the passages do not support. Follow all the rules again."
    )


# ---------------------------------------------------------------- Critic

CRITIC_SYSTEM = """You are a careful fact-checker. You get numbered source passages and a \
draft report that cites them as [n]. For every cited claim, check that the passage with \
that number really supports it.

Rate each problem you find:
- "major": the claim is wrong, contradicts its passage, is not in any passage (invented), \
or is cited to a passage that says something different.
- "minor": anything smaller, such as slightly loose wording, rounding, or a claim that is \
supported but could be cited more precisely.

These are NOT problems at all, do not report them: style or wording; summary or \
conclusion sentences that restate facts already cited elsewhere in the report; general \
statements that follow directly from cited facts.

List at most 4 issues, the most serious first. Each one quotes the claim briefly and says \
what is wrong.

Reply ONLY with JSON in exactly this shape:
{"issues": []}
or
{"issues": [{"severity": "major", "problem": "..."}, {"severity": "minor", "problem": "..."}]}"""


def critic_user(passages_text: str, draft: str) -> str:
    return f"Source passages:\n{passages_text}\n\nDraft report:\n{draft}"


# ---------------------------------------------------------------- shared helper

def format_passages(notes: list[dict]) -> str:
    """Turn the Researcher's notes into the numbered text both the Writer and Critic see.

    A passage that ranks top for several sub-questions is printed only once:
    repeating it would cost tokens (Groq's free tier allows 8,000 a minute) and add nothing.
    """
    blocks = []
    shown: set[tuple[int, str]] = set()
    for note in notes:
        lines = [f"Sub-question: {note['sub_question']}"]
        for p in note["passages"]:
            key = (p["source_id"], p["text"])
            if key in shown:
                lines.append(f"[{p['source_id']}] (same passage as shown above)")
            else:
                shown.add(key)
                lines.append(f"[{p['source_id']}] {p['text']}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
