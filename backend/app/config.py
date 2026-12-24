"""Application settings, read from environment variables."""

import os
import re

from app.ai.chat import ChatProvider, GeminiChat, MockChat
from app.ai.provider import EmbeddingProvider, GeminiEmbeddings, MockEmbeddings

MIN_CODE_LENGTH = 16
DEFAULT_REDIS_URL = "redis://127.0.0.1:6379/0"


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is not set. See .env.example.")
    return value


def load_config() -> dict[str, object]:
    # Hosts give out postgresql:// addresses; SQLAlchemy also needs the driver name.
    url = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", _require("DATABASE_URL"))
    code = os.environ.get("DEMO_ACCESS_CODE", "").strip()
    # Render sets RENDER itself. Refuse to start there unprotected or with a guessable code.
    if (code or os.environ.get("RENDER")) and len(code) < MIN_CODE_LENGTH:
        raise ConfigError(f"DEMO_ACCESS_CODE needs at least {MIN_CODE_LENGTH} characters")
    limit = os.environ.get("DAILY_INVESTIGATION_LIMIT", "").strip()
    return {
        "SQLALCHEMY_DATABASE_URI": url,
        "DEMO_ACCESS_CODE": code,
        "DAILY_INVESTIGATION_LIMIT": int(limit) if limit else None,
        "REDIS_URL": os.environ.get("REDIS_URL", "").strip() or DEFAULT_REDIS_URL,
    }


# The larger Flash models timed out on the free tier when tested (2026-12-20).
DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"


def load_ai_providers() -> tuple[EmbeddingProvider, ChatProvider]:
    name = _require("AI_PROVIDER")
    if name == "mock":
        return MockEmbeddings(), MockChat()
    if name == "gemini":
        api_key = _require("GOOGLE_API_KEY")
        model = os.environ.get("LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL
        return GeminiEmbeddings(api_key), GeminiChat(api_key, model)
    raise ConfigError(f"AI_PROVIDER must be 'mock' or 'gemini', not {name!r}.")
