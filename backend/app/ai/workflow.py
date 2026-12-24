"""The investigation as a LangGraph graph: fixed steps, one model choice, no loops.

choose_tools -> search -> write_report   (evidence found)
                       -> no_evidence    (nothing found; no second model call)
"""

from collections.abc import Callable
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.ai.chat import ChatProvider, ToolRequest
from app.ai.prompts import TOOLS_SYSTEM, tools_prompt
from app.ai.provider import EmbeddingProvider
from app.ai.report import ModelReport, Report, ToolTrace
from app.ai.retrieval import MAX_QUERY_CHARS, Evidence
from app.ai.synthesis import no_evidence_draft, write_valid_report
from app.ai.tools import KNOWLEDGE_BASE, build_tools, run_tools


class State(TypedDict, total=False):
    """Passed between nodes. Each node returns only the keys it changes."""

    error_log: str
    service: str | None
    requests: list[ToolRequest]
    evidence: list[Evidence]
    trace: list[ToolTrace]
    report: Report


def investigate(
    error_log: str,
    service: str | None,
    embeddings: EmbeddingProvider,
    chat: ChatProvider,
    on_step: Callable[[str], None] = lambda step: None,
) -> Report:
    tools = build_tools(embeddings)

    def choose_tools(state: State) -> State:
        on_step("choosing_searches")
        prompt = tools_prompt(state["error_log"], state["service"])
        return {"requests": chat.choose_tools(TOOLS_SYSTEM, prompt, list(tools.values()))}

    def search(state: State) -> State:
        evidence, trace = run_tools(state["requests"], tools, on_step)
        searched = {step.tool for step in trace if step.outcome == "ok"}
        if not evidence and KNOWLEDGE_BASE not in searched:
            # The model asked for nothing usable. Check the runbooks before giving up.
            query = state["error_log"][:MAX_QUERY_CHARS]
            request = ToolRequest(KNOWLEDGE_BASE, {"query": query})
            evidence, fallback = run_tools([request], tools, on_step)
            trace += [step.model_copy(update={"fallback": True}) for step in fallback]
        return {"evidence": evidence, "trace": trace}

    def has_evidence(state: State) -> Literal["write_report", "no_evidence"]:
        return "write_report" if state["evidence"] else "no_evidence"

    def write_report(state: State) -> State:
        on_step("writing_report")
        draft = write_valid_report(state["error_log"], state["evidence"], chat)
        return {"report": _finish(draft, state)}

    def no_evidence(state: State) -> State:
        return {"report": _finish(no_evidence_draft(), state)}

    graph = StateGraph(State)
    for node in (choose_tools, search, write_report, no_evidence):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "choose_tools")
    graph.add_edge("choose_tools", "search")
    graph.add_conditional_edges("search", has_evidence)
    graph.add_edge("write_report", END)
    graph.add_edge("no_evidence", END)
    return graph.compile().invoke({"error_log": error_log, "service": service})["report"]


def _finish(draft: ModelReport, state: State) -> Report:
    """Attach evidence and trace from our own records, never from model output."""
    return Report(**draft.model_dump(), evidence=state["evidence"], trace=state["trace"])
