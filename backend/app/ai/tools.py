"""The only two actions the model can request. Both are read-only searches."""

import time
from collections.abc import Callable
from typing import Annotated

from langchain_core.tools import StructuredTool
from pydantic import Field, ValidationError

from app.ai.chat import ToolRequest
from app.ai.provider import EmbeddingProvider
from app.ai.report import ToolTrace
from app.ai.retrieval import (
    MAX_QUERY_CHARS,
    Evidence,
    search_incidents,
    search_knowledge_base,
)
from app.schemas import NoNul, OptionalShortText, RequestModel

KNOWLEDGE_BASE = "search_knowledge_base"
SIMILAR_INCIDENTS = "search_similar_incidents"
MAX_REQUESTS = 10  # how many requests we even look at; at most one per tool is run
STEPS = {KNOWLEDGE_BASE: "searching_runbooks", SIMILAR_INCIDENTS: "searching_incidents"}

Query = Annotated[str, Field(min_length=1, max_length=MAX_QUERY_CHARS), NoNul]


class KnowledgeBaseArgs(RequestModel):
    query: Query


class SimilarIncidentsArgs(RequestModel):
    query: Query
    service: OptionalShortText = None


def build_tools(embeddings: EmbeddingProvider) -> dict[str, StructuredTool]:
    """The allowlist. The model sees names, descriptions and argument schemas, never the code."""
    tools = [
        StructuredTool.from_function(
            lambda query: search_knowledge_base(embeddings, query),
            name=KNOWLEDGE_BASE,
            description="Search troubleshooting runbooks by meaning. Describe the problem.",
            args_schema=KnowledgeBaseArgs,
        ),
        StructuredTool.from_function(
            search_incidents,
            name=SIMILAR_INCIDENTS,
            description=(
                "Search resolved past incidents by keyword. Use distinctive words from the error. "
                "Set service only to limit results to that exact service name."
            ),
            args_schema=SimilarIncidentsArgs,
        ),
    ]
    return {tool.name: tool for tool in tools}


def run_tools(
    requests: list[ToolRequest],
    tools: dict[str, StructuredTool],
    on_step: Callable[[str], None] = lambda step: None,
) -> tuple[list[Evidence], list[ToolTrace]]:
    """Run each tool at most once. Bad requests are recorded and skipped, not fatal."""
    found: dict[str, Evidence] = {}
    trace: list[ToolTrace] = []
    used: set[str] = set()
    for request in requests[:MAX_REQUESTS]:
        name = request.name[:100]
        tool = tools.get(request.name)
        if tool is None or name in used:
            outcome = "unknown_tool" if tool is None else "duplicate"
            trace.append(ToolTrace(tool=name, outcome=outcome))
            continue
        started = time.perf_counter()
        try:
            tool.args_schema.model_validate(request.args)
            on_step(STEPS[name])
            results = tool.invoke(request.args)  # validates args against the schema first
        except ValidationError:
            trace.append(ToolTrace(tool=name, outcome="invalid_arguments"))
            continue
        used.add(name)
        found |= {item.id: item for item in results}
        trace.append(
            ToolTrace(
                tool=name,
                outcome="ok",
                query=str(request.args["query"]),
                result_count=len(results),
                duration_ms=round((time.perf_counter() - started) * 1000),
            )
        )
    return list(found.values()), trace
