"""Chat model boundary: the model picks searches, then writes a ModelReport."""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, NamedTuple, Protocol

from langchain_core.tools import BaseTool
from pydantic import BaseModel

from app.ai.report import Hypothesis, ModelReport
from app.errors import InvalidModelOutputError, ProviderUnavailableError

TIMEOUT_SECONDS = 20  # per attempt
MAX_OUTPUT_TOKENS = 8192  # includes the model's own thinking tokens


class ToolRequest(NamedTuple):
    """A search the model asked for. Untrusted until run_tools has checked it."""

    name: str
    args: dict[str, Any]


class ChatProvider(Protocol):
    model: str

    def choose_tools(
        self, system: str, prompt: str, tools: list[BaseTool]
    ) -> list[ToolRequest]: ...

    def write_report(self, system: str, prompt: str) -> ModelReport: ...


class StructuredWriter(Protocol):
    """Fills in any schema. ChatProvider is only what an investigation needs."""

    model: str

    def write[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T: ...


class MockChat:
    """Canned output citing the first evidence id. Proves plumbing only; it does not reason."""

    model = "mock-chat-v1"

    def choose_tools(self, system: str, prompt: str, tools: list[BaseTool]) -> list[ToolRequest]:
        query = json.loads(prompt)["error_log"][:500]
        return [ToolRequest(tool.name, {"query": query}) for tool in tools]

    def write_report(self, system: str, prompt: str) -> ModelReport:
        first_id = re.search(r'"id": "((?:DOC|INC):[^"]+)"', prompt)
        return ModelReport(
            status="completed",
            summary="[MOCK] Canned report. No AI model was used.",
            hypotheses=[
                Hypothesis(
                    title="[MOCK] First retrieved item",
                    rationale="[MOCK] Cites the first search result without reading it.",
                    evidence_ids=[first_id[1] if first_id else "none"],
                    verification_steps=[],
                )
            ],
            recommended_actions=[],
            missing_information=[],
        )


class GeminiChat:
    def __init__(self, api_key: str, model: str) -> None:
        from langchain_google_genai import ChatGoogleGenerativeAI

        self.model = model
        self._client = ChatGoogleGenerativeAI(
            model=model,
            api_key=api_key,
            vertexai=False,
            timeout=TIMEOUT_SECONDS,
            max_retries=2,  # total attempts, so one retry. The free tier often returns a brief 503.
            max_output_tokens=MAX_OUTPUT_TOKENS,
        )

    def choose_tools(self, system: str, prompt: str, tools: list[BaseTool]) -> list[ToolRequest]:
        with _translate_errors():
            # bind_tools only describes the tools. The model replies with requests; we run them.
            message = self._client.bind_tools(tools).invoke([("system", system), ("human", prompt)])
        requests = [ToolRequest(call["name"], call["args"]) for call in message.tool_calls]
        # Unparseable arguments: empty args fail validation later, so the trace records them.
        bad = [ToolRequest(call["name"] or "", {}) for call in message.invalid_tool_calls]
        return requests + bad

    def write_report(self, system: str, prompt: str) -> ModelReport:
        return self.write(system, prompt, ModelReport)

    def write[T: BaseModel](self, system: str, prompt: str, schema: type[T]) -> T:
        # The provider constrains output to this schema, and Pydantic then validates it here.
        writer = self._client.with_structured_output(schema, method="json_schema")
        with _translate_errors():
            result = writer.invoke([("system", system), ("human", prompt)])
        if not isinstance(result, schema):  # e.g. an empty or blocked response
            raise InvalidModelOutputError("The AI model returned no usable answer")
        return result


@contextmanager
def _translate_errors() -> Iterator[None]:
    """Turn provider library exceptions into our own, so callers never depend on Google's."""
    import httpx2
    from google.genai.errors import APIError
    from langchain_core.exceptions import ModelRefusalError, OutputParserException
    from langchain_google_genai._common import GoogleGenerativeAIError

    try:
        yield
    except OutputParserException as exc:
        raise InvalidModelOutputError("The AI model returned a malformed report") from exc
    except ModelRefusalError as exc:
        raise InvalidModelOutputError("The AI model declined to answer") from exc
    except (GoogleGenerativeAIError, APIError, httpx2.HTTPError) as exc:
        raise ProviderUnavailableError(
            "The AI model is unavailable. Check the API key and quota, then retry."
        ) from exc
