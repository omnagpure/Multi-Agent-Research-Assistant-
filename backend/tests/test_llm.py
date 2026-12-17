"""Tests for the LLM wrapper's retry logic, with a fake OpenAI client (no network)."""

import httpx2
import pytest
from openai import RateLimitError

from app import llm as llm_module
from app.llm import LLM, QuotaExhaustedError, parse_json


def rate_limit_error(retry_after: str) -> RateLimitError:
    request = httpx2.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx2.Response(429, headers={"retry-after": retry_after}, request=request)
    return RateLimitError("rate limited", response=response, body=None)


class FakeCompletions:
    """Raises the given errors in order, then returns 'ok'."""

    def __init__(self, errors):
        self.errors, self.calls = list(errors), 0

    def create(self, **kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        message = type("M", (), {"content": "ok"})()
        return type("R", (), {"choices": [type("C", (), {"message": message})()]})()


def make_llm(errors) -> tuple[LLM, FakeCompletions]:
    llm = LLM.__new__(LLM)  # skip __init__: no key or real client needed
    completions = FakeCompletions(errors)
    llm.client = type("Client", (), {"chat": type("Chat", (), {"completions": completions})()})()
    llm.model = "fake-model"
    return llm, completions


def test_retries_short_rate_limit(monkeypatch):
    waits = []
    monkeypatch.setattr(llm_module.time, "sleep", waits.append)
    llm, completions = make_llm([rate_limit_error("3")])
    assert llm.chat("system", "user") == "ok"
    assert completions.calls == 2
    assert waits == [3.5]  # used Groq's retry-after (+0.5s margin)


def test_gives_up_at_once_when_quota_is_exhausted(monkeypatch):
    monkeypatch.setattr(llm_module.time, "sleep", lambda s: pytest.fail("should not wait hours"))
    llm, completions = make_llm([rate_limit_error("3600")])
    with pytest.raises(QuotaExhaustedError):
        llm.chat("system", "user")
    assert completions.calls == 1


def test_parse_json_handles_code_fences_and_errors():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json("not json")
    with pytest.raises(ValueError):
        parse_json("[1, 2]")  # valid JSON, but not an object
