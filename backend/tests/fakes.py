"""Fake LLM, search and fetch so agent and graph tests run offline with no API key."""

from app.prompts import CRITIC_SYSTEM, PLANNER_SYSTEM, WRITER_SYSTEM

GOOD_DRAFT = """## Summary
Solar power is growing quickly in India [1].

## Growth of solar power
Installed solar capacity grew 20% in 2024 [1][2].

## Conclusion
Solar power matters for India's future [2]."""

APPROVE = {"approved": True, "issues": []}
REJECT = {"approved": False, "issues": ["Claim about 20% growth is not supported by [2]."]}


class FakeLLM:
    """Returns scripted replies, one per call, and records every call.

    Each script is a list; the last item repeats once the list runs out.
    An Exception in a script is raised instead of returned (to simulate broken JSON).
    """

    def __init__(self, plans=None, drafts=None, verdicts=None):
        self.plans = list(plans or [{"sub_questions": ["What is solar power?", "How fast is solar power growing?"]}])
        self.drafts = list(drafts or [GOOD_DRAFT])
        self.verdicts = list(verdicts or [APPROVE])
        self.calls: list[tuple[str, str]] = []  # (system prompt, user prompt)
        self.efforts: dict[str, str | None] = {}  # system prompt -> reasoning_effort last used

    @staticmethod
    def _next(script: list):
        item = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(item, Exception):
            raise item
        return item

    def chat(self, system: str, user: str, reasoning_effort: str | None = None) -> str:
        self.calls.append((system, user))
        self.efforts[system] = reasoning_effort
        assert system == WRITER_SYSTEM, "only the Writer uses plain chat"
        return self._next(self.drafts)

    def chat_json(self, system: str, user: str, reasoning_effort: str | None = None) -> dict:
        self.calls.append((system, user))
        self.efforts[system] = reasoning_effort
        if system == PLANNER_SYSTEM:
            return self._next(self.plans)
        if system == CRITIC_SYSTEM:
            return self._next(self.verdicts)
        raise AssertionError("unexpected system prompt")

    def count(self, system: str) -> int:
        return sum(1 for s, _ in self.calls if s == system)


# Short enough (60 words) to be a single passage, so each fake page gives exactly
# one candidate and both sources reach the top 3, whatever the chunk size.
PAGE_TEXT = " ".join(["Solar power in India is growing fast and installed capacity keeps rising."] * 5)


def fake_search(query: str, k: int = 3) -> list[dict]:
    """The same two sites for every query, so we can test that URLs are de-duplicated."""
    return [
        {"title": "Solar report", "url": "https://solar.example.com", "snippet": "Solar power snippet one."},
        {"title": "Energy news", "url": "https://energy.example.com", "snippet": "Solar power snippet two."},
    ][:k]


def fake_fetch(url: str) -> str | None:
    return PAGE_TEXT


def failing_fetch(url: str) -> str | None:
    return None
