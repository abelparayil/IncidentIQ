"""Application settings, read from environment variables."""

import os

from app.ai.chat import ChatProvider, GeminiChat, MockChat
from app.ai.provider import EmbeddingProvider, GeminiEmbeddings, MockEmbeddings


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is not set. See .env.example.")
    return value


def load_config() -> dict[str, object]:
    return {"SQLALCHEMY_DATABASE_URI": _require("DATABASE_URL")}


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
