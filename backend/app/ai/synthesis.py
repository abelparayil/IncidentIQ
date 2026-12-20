"""Grounded answer: let the model write from the evidence, then verify what it wrote."""

from app.ai.chat import ChatProvider
from app.ai.prompts import REPORT_SYSTEM, repair_prompt, report_prompt
from app.ai.report import ModelReport, validate_report
from app.ai.retrieval import Evidence
from app.errors import InvalidModelOutputError


def write_valid_report(error_log: str, evidence: list[Evidence], chat: ChatProvider) -> ModelReport:
    """Ask for a report, allowing one repair attempt if it fails validation."""
    prompt = report_prompt(error_log, evidence)
    try:
        return _write_once(prompt, evidence, chat)
    except InvalidModelOutputError as exc:
        return _write_once(repair_prompt(prompt, exc.message), evidence, chat)


def _write_once(prompt: str, evidence: list[Evidence], chat: ChatProvider) -> ModelReport:
    draft = chat.write_report(REPORT_SYSTEM, prompt)
    validate_report(draft, evidence)
    return draft


def no_evidence_draft() -> ModelReport:
    return ModelReport(
        status="insufficient_evidence",
        summary="No stored runbook or incident matched this error, so no cause is suggested.",
        hypotheses=[],
        recommended_actions=[],
        missing_information=[
            "The full error message and stack trace",
            "The affected service, environment and time",
            "Recent deployments or configuration changes",
        ],
    )
