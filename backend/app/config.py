"""App settings, read once from environment variables (and backend/.env if present)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env no matter which folder the app is started from.
# Real environment variables (e.g. on Render) win over the .env file.
load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)


def _int(name: str, default: int) -> int:
    """Read an integer env var, falling back to the default if missing or invalid."""
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _list(name: str, default: str) -> list[str]:
    """Read a comma-separated env var into a clean list."""
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # LLM
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # How long a reasoning model "thinks" before answering: low / medium / high.
    # Empty = don't send it (needed for models that aren't reasoning models).
    groq_reasoning_effort: str = os.getenv("GROQ_REASONING_EFFORT", "low").strip()

    # Which LLM to use: "groq" or "gemini". Both speak the OpenAI API.
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq").strip().lower()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_reasoning_effort: str = os.getenv("GEMINI_REASONING_EFFORT", "low").strip()

    @property
    def llm_api_key(self) -> str:
        return self.gemini_api_key if self.llm_provider == "gemini" else self.groq_api_key

    @property
    def llm_model(self) -> str:
        return self.gemini_model if self.llm_provider == "gemini" else self.groq_model

    @property
    def llm_base_url(self) -> str:
        return self.gemini_base_url if self.llm_provider == "gemini" else self.groq_base_url

    @property
    def llm_reasoning_effort(self) -> str:
        return self.gemini_reasoning_effort if self.llm_provider == "gemini" else self.groq_reasoning_effort

    # Search fallback (optional)
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")
    # "auto" = DuckDuckGo first, Tavily fallback; "tavily" = skip DuckDuckGo.
    # Ignored (DuckDuckGo only) when there is no Tavily key.
    search_provider: str = os.getenv("SEARCH_PROVIDER", "auto").strip().lower()

    # Network: see app/http.py for why
    force_ipv4: bool = os.getenv("FORCE_IPV4", "true").strip().lower() != "false"

    # Agent limits
    max_revisions: int = _int("MAX_REVISIONS", 2)
    max_pages: int = _int("MAX_PAGES", 10)

    # API
    allowed_origins: list[str] = field(
        default_factory=lambda: _list("ALLOWED_ORIGINS", "http://localhost:3000")
    )
    rate_limit_runs: int = _int("RATE_LIMIT_RUNS", 5)
    rate_limit_window_seconds: int = _int("RATE_LIMIT_WINDOW_SECONDS", 600)


# One shared settings object for the whole app.
settings = Settings()
