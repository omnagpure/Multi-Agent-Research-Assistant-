"""FastAPI backend: GET /health and POST /api/research (a Server-Sent Events stream).

Run locally (from the backend folder):
    .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload
"""

import json
import logging
import time
from collections import defaultdict, deque
from typing import Annotated, AsyncIterator

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import APIError
from pydantic import BaseModel, StringConstraints
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import iterate_in_threadpool

from app.config import settings
from app.graph import build_graph, build_markdown, cited_sources, route_after_critic
from app.llm import QuotaExhaustedError
from app.state import initial_state

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Multi-Agent Research Assistant")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,  # only our frontend may call the API from a browser
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# ---------------------------------------------------------------- input and rate limit

class ResearchRequest(BaseModel):
    # Pydantic rejects bad input with a 422 before our code runs.
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=200)]


class RateLimiter:
    """Allow `limit` runs per IP in a sliding window of `window` seconds.

    Kept in memory: simple, and enough for one free server. It resets on restart
    and isn't shared between servers; at scale this would move to Redis.
    """

    def __init__(self, limit: int, window: int):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> float:
        """Record a run and return 0, or return how many seconds until one is allowed."""
        now = time.monotonic()
        hits = self.hits[key]
        while hits and now - hits[0] > self.window:  # forget runs outside the window
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window - (now - hits[0])
        hits.append(now)
        return 0


limiter = RateLimiter(settings.rate_limit_runs, settings.rate_limit_window_seconds)


def client_ip(request: Request) -> str:
    """The visitor's IP. Behind Render's proxy the real one is in X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# These two are FastAPI dependencies so tests can swap in a fake graph and a fresh limiter.
def get_graph():
    return build_graph()


def get_limiter() -> RateLimiter:
    return limiter


# ---------------------------------------------------------------- the event stream

STATUS_MESSAGES = {
    "planner": "Splitting the topic into sub-questions…",
    "researcher": "Searching the web and reading pages…",
    "writer": "Writing the report…",
    "critic": "Fact-checking the draft against the sources…",
}


def next_agent(finished: str, state: dict) -> str | None:
    """Which agent runs after `finished`, so the UI can show it as 'working'."""
    if finished == "critic":
        return "writer" if route_after_critic(state, settings.max_revisions) == "revise" else None
    return {"planner": "researcher", "researcher": "writer", "writer": "critic"}.get(finished)


def status_event(agent: str, state: dict | None = None) -> dict:
    message = STATUS_MESSAGES[agent]
    if agent == "writer" and state and state.get("draft"):
        message = "Revising the draft to fix the Critic's issues…"
    return {"type": "status", "agent": agent, "message": message}


def error_message(exc: Exception) -> str:
    """A safe message for the user; the full error goes to the server log only."""
    if isinstance(exc, QuotaExhaustedError):
        return "The free AI quota is used up for now. Please try again later."
    if isinstance(exc, APIError):
        return "The AI service had a problem. Please try again in a minute."
    return "Something went wrong during the research. Please try again."


async def research_events(topic: str, graph) -> AsyncIterator[dict]:
    """Run the graph and yield one SSE message per step.

    graph.stream() is ordinary blocking code (it waits on Groq and websites), so it
    runs in a worker thread; the server stays free to handle other requests.
    """
    def sse(payload: dict) -> dict:
        return {"data": json.dumps(payload)}

    yield sse(status_event("planner"))
    seen, state = 0, None
    try:
        stream = graph.stream(initial_state(topic), stream_mode="values")
        async for state in iterate_in_threadpool(stream):
            new_events, seen = state["events"][seen:], len(state["events"])
            for event in new_events:
                yield sse(event)
            if new_events and (upcoming := next_agent(new_events[-1]["agent"], state)):
                yield sse(status_event(upcoming, state))

        sources = cited_sources(state["draft"], state["sources"])
        yield sse({
            "type": "result",
            "report": state["draft"],
            "markdown": build_markdown(topic, state["draft"], sources),
            "sources": sources,
            "revisions": state["revision_count"],
            "approved": bool(state["critique"].get("approved")),
        })
    except Exception as exc:  # never let a crash end the stream without telling the user
        logger.exception("Research run failed for topic %r", topic)
        yield sse({"type": "error", "message": error_message(exc)})


# ---------------------------------------------------------------- routes

@app.get("/health")
def health() -> dict:
    """Cheap check; the frontend also calls it to wake Render's sleeping free server."""
    return {"status": "ok"}


@app.post("/api/research")
async def research(body: ResearchRequest, request: Request,
                   graph=Depends(get_graph), rate_limiter: RateLimiter = Depends(get_limiter)):
    wait = rate_limiter.check(client_ip(request))
    if wait:
        minutes = max(1, round(wait / 60))
        return JSONResponse(
            status_code=429,
            content={"detail": f"Too many research runs. Please try again in about {minutes} minute(s)."},
            headers={"Retry-After": str(int(wait) + 1)},
        )
    logger.info("Research started: %r", body.topic)
    return EventSourceResponse(research_events(body.topic, graph))
