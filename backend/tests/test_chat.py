from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.ai.chat import GeminiChat
from app.errors import InvalidModelOutputError


class Answer(BaseModel):
    text: str


def gemini_returning(result: object) -> GeminiChat:
    """A real adapter with the network client replaced."""
    chat = GeminiChat("not-a-key", "test-model")
    writer = SimpleNamespace(invoke=lambda messages: result)
    chat._client = SimpleNamespace(with_structured_output=lambda schema, method: writer)
    return chat


def test_write_returns_the_requested_schema() -> None:
    assert gemini_returning(Answer(text="ok")).write("s", "p", Answer) == Answer(text="ok")


def test_write_rejects_an_empty_response() -> None:
    with pytest.raises(InvalidModelOutputError):
        gemini_returning(None).write("s", "p", Answer)
