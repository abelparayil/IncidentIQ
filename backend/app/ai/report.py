"""The report contract: what the model may write, and what the server adds and checks."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.ai.retrieval import Evidence
from app.errors import InvalidModelOutputError
from app.schemas import NoNul

Text = Annotated[str, Field(min_length=1, max_length=1000), NoNul]
Status = Literal["completed", "insufficient_evidence"]


class Hypothesis(BaseModel):
    title: Text
    rationale: Text
    evidence_ids: Annotated[list[str], Field(min_length=1, max_length=7)]
    verification_steps: Annotated[list[Text], Field(max_length=5)]


class ModelReport(BaseModel):
    """Everything the model is allowed to author. It can reference evidence, not quote it."""

    status: Status
    summary: Text
    hypotheses: Annotated[list[Hypothesis], Field(max_length=3)]
    recommended_actions: Annotated[list[Text], Field(max_length=5)]
    missing_information: Annotated[list[Text], Field(max_length=5)]


class ToolTrace(BaseModel):
    """What one tool request actually did, measured by the server."""

    tool: str
    outcome: Literal["ok", "unknown_tool", "duplicate", "invalid_arguments"]
    query: str | None = None
    result_count: int = 0
    duration_ms: int = 0
    fallback: bool = False  # True when the server ran this search, not the model


class Report(ModelReport):
    """The model's text plus evidence and trace added by the server."""

    evidence: list[Evidence]
    trace: list[ToolTrace]


def validate_report(draft: ModelReport, evidence: list[Evidence]) -> None:
    """Check rules that a JSON schema cannot express. Knows nothing about LLMs or the agent.

    This proves each citation refers to evidence we retrieved. It cannot prove that the
    evidence really supports the claim: that needs evaluation and a human reader.
    """
    known_ids = {item.id for item in evidence}
    cited_ids = {cited for item in draft.hypotheses for cited in item.evidence_ids}
    if unknown := cited_ids - known_ids:
        raise InvalidModelOutputError(f"Report cites unknown evidence: {sorted(unknown)}")
    if draft.status == "completed" and not draft.hypotheses:
        raise InvalidModelOutputError("A completed report needs at least one hypothesis")
    if draft.status == "insufficient_evidence":
        if draft.hypotheses:
            raise InvalidModelOutputError("An insufficient_evidence report must have no hypotheses")
        if not draft.missing_information:
            raise InvalidModelOutputError("Insufficient evidence must list missing_information")
