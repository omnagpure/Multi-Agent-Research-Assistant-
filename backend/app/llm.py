"""A small wrapper around the LLM API (Groq by default, or Gemini).

Groq and Gemini both speak the same API as OpenAI, so we use the official `openai` SDK and only
change the base_url. Every agent talks to the LLM through this one class, which
means tests can swap in a FakeLLM with the same two methods: chat() and chat_json().
"""

import json
import logging
import time

import httpx2  # the HTTP library the openai SDK uses internally
from openai import (APIConnectionError, APITimeoutError, DefaultHttpxClient, InternalServerError, OpenAI,
                    RateLimitError)

from app import http
from app.config import settings

logger = logging.getLogger(__name__)

MAX_RETRIES = 4          # attempts after the first one, for rate limits / network blips
BASE_DELAY_SECONDS = 2   # wait 2s, 4s, 8s, 16s between retries (exponential backoff)
MAX_DELAY_SECONDS = 60  # if Groq asks us to wait longer than this, give up instead


class QuotaExhaustedError(RuntimeError):
    """Groq's limit won't reset soon (e.g. the daily request quota is used up)."""


def _retry_delay(exc: Exception, attempt: int) -> float:
    """How long to wait before retrying.

    On a 429, Groq says how long to wait in the `retry-after` header; using it
    avoids both retrying too early and waiting longer than needed.
    Otherwise use exponential backoff.
    """
    response = getattr(exc, "response", None)
    if response is not None:
        try:
            return float(response.headers.get("retry-after", "")) + 0.5
        except ValueError:
            pass
    return BASE_DELAY_SECONDS * 2**attempt


class LLM:
    """Talks to Groq. Use get_llm() to get the shared instance."""

    def __init__(self, api_key: str, model: str, base_url: str):
        if not api_key:
            raise RuntimeError(
                f"{settings.llm_provider.upper()} API key is not set (GROQ_API_KEY or GEMINI_API_KEY). Copy backend/.env.example to backend/.env and add your key."
            )
        # max_retries=0: we do our own retries below so the behaviour is easy to see and explain.
        self.client = OpenAI(
            api_key=api_key, base_url=base_url, max_retries=0, timeout=180,  # long reports can take a while to write
            http_client=DefaultHttpxClient(transport=http.transport(httpx2)),
        )
        self.model = model

    def _complete(self, system: str, user: str, json_mode: bool, reasoning_effort: str | None) -> str:
        """Send one chat request, retrying with backoff on rate limits and network errors."""
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        # Hidden reasoning tokens count toward Groq's tokens-per-minute limit, so we
        # keep reasoning low by default and let the Critic ask for more.
        effort = settings.llm_reasoning_effort if reasoning_effort is None else reasoning_effort
        if effort:
            extra["reasoning_effort"] = effort
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.2,  # low = more factual, less creative
                    **extra,
                )
                return response.choices[0].message.content or ""
            except (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError) as exc:  # 5xx = overloaded
                if attempt == MAX_RETRIES:
                    raise
                wait = _retry_delay(exc, attempt)
                if wait > MAX_DELAY_SECONDS:
                    # A per-minute limit resets within a minute; a longer wait means the
                    # daily quota is gone, and retrying would only keep the user waiting.
                    raise QuotaExhaustedError(f"Groq asked us to wait {wait:.0f}s") from exc
                logger.warning("LLM call failed (%s), retrying in %.0fs", type(exc).__name__, wait)
                time.sleep(wait)
        return ""  # unreachable, keeps type checkers happy

    def chat(self, system: str, user: str, reasoning_effort: str | None = None) -> str:
        """Plain text reply. reasoning_effort=None uses the GROQ_REASONING_EFFORT setting."""
        return self._complete(system, user, json_mode=False, reasoning_effort=reasoning_effort)

    def chat_json(self, system: str, user: str, reasoning_effort: str | None = None) -> dict:
        """Reply parsed as a JSON object. Raises ValueError if the model returns broken JSON.

        The system prompt must mention JSON and describe the expected keys.
        Callers (e.g. the Planner) decide whether to retry or fall back.
        """
        text = self._complete(system, user, json_mode=True, reasoning_effort=reasoning_effort)
        return parse_json(text)


def parse_json(text: str) -> dict:
    """Parse a JSON object from model output, tolerating ```json code fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.removeprefix("json").strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM did not return valid JSON: {text[:200]!r}") from exc
    if not isinstance(data, dict):
        raise ValueError("LLM returned JSON, but not an object")
    return data


_llm: LLM | None = None


def get_llm() -> LLM:
    """Return the shared LLM client, created on first use (so tests never need a key)."""
    global _llm
    if _llm is None:
        _llm = LLM(settings.llm_api_key, settings.llm_model, settings.llm_base_url)
    return _llm


if __name__ == "__main__":
    # Smoke test: `python -m app.llm` from the backend folder.
    llm = get_llm()
    models = sorted(m.id.removeprefix("models/") for m in llm.client.models.list().data)
    print(f"{settings.llm_provider} models available to your key:")
    for model_id in models:
        marker = "  <- in use" if model_id == llm.model else ""
        print(f"  {model_id}{marker}")
    if llm.model not in models:
        print(f"\nWARNING: model {llm.model} is not in the list. Pick one from above.")

    print("\nText test:", llm.chat("You are concise.", "Say hello in five words."))
    print("JSON test:", llm.chat_json(
        'Reply only with JSON like {"sub_questions": ["..."]}.',
        "Give 2 sub-questions about solar power in India.",
    ))
