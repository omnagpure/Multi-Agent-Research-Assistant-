"""Planner agent: splits the topic into 3-5 focused sub-questions."""

import logging

from app.prompts import PLANNER_SYSTEM, planner_user
from app.state import ResearchState, make_event

logger = logging.getLogger(__name__)

MAX_SUB_QUESTIONS = 5


def _validate(data: dict) -> list[str]:
    """Return clean sub-questions, or raise ValueError if the JSON has the wrong shape."""
    questions = data.get("sub_questions")
    if not isinstance(questions, list):
        raise ValueError("'sub_questions' is missing or not a list")
    cleaned = [q.strip() for q in questions if isinstance(q, str) and q.strip()]
    if not cleaned:
        raise ValueError("'sub_questions' is empty")
    return cleaned[:MAX_SUB_QUESTIONS]


def run_planner(state: ResearchState, llm) -> dict:
    """Ask the LLM for sub-questions. Retry once on bad JSON, then fall back to the topic itself."""
    topic = state["topic"]
    sub_questions = None

    for attempt in (1, 2):
        try:
            sub_questions = _validate(llm.chat_json(PLANNER_SYSTEM, planner_user(topic)))
            break
        except ValueError as exc:
            logger.warning("Planner attempt %d returned bad JSON: %s", attempt, exc)

    if sub_questions is None:
        # Researching the whole topic as one question is worse, but the run still finishes.
        sub_questions = [topic]
        message = "Could not plan sub-questions; researching the topic as a whole"
    else:
        message = f"Created {len(sub_questions)} sub-questions"

    return {
        "sub_questions": sub_questions,
        "events": [make_event("planner", message, {"sub_questions": sub_questions})],
    }
