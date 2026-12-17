"""The shared state that flows through the LangGraph.

Each agent reads what it needs from this dict and returns only the keys it changed.
LangGraph merges those updates into the state before the next agent runs.
"""

import operator
from typing import Annotated, TypedDict


class ResearchState(TypedDict):
    topic: str
    sub_questions: list[str]
    sources: list[dict]        # [{"id": 1, "url": ..., "title": ...}]; ids are global and stable
    notes: list[dict]          # [{"sub_question": ..., "passages": [{"source_id": 1, "text": ...}]}]
    draft: str                 # markdown report with [n] citations
    critique: dict             # {"approved": bool, "issues": [str]}
    revision_count: int        # how many times the Writer has rewritten the draft
    # `operator.add` is a reducer: when an agent returns {"events": [new_event]},
    # LangGraph APPENDS it to the list instead of replacing the whole list.
    events: Annotated[list[dict], operator.add]


def initial_state(topic: str) -> ResearchState:
    """The empty state a run starts from."""
    return {
        "topic": topic,
        "sub_questions": [],
        "sources": [],
        "notes": [],
        "draft": "",
        "critique": {},
        "revision_count": 0,
        "events": [],
    }


def make_event(agent: str, message: str, data: dict | None = None) -> dict:
    """One log entry shown in the UI timeline, e.g. 'planner: Created 4 sub-questions'."""
    return {"type": "agent", "agent": agent, "message": message, "data": data or {}}
