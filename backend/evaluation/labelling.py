"""Grading by hand, in the terminal. Never shows the judge's answers."""

import hashlib

import click

from app.ai.report import Report
from evaluation.cases import Case
from evaluation.grading import Grade
from evaluation.records import Attempt


def choose_sample(attempts: dict[str, Attempt], size: int = 30) -> list[Attempt]:
    """Pick by hash, so nobody chooses favourites, and cover every case before repeating one."""
    by_case: dict[int, list[Attempt]] = {}
    for attempt in sorted(attempts.values(), key=_shuffled):
        if attempt.report:
            by_case.setdefault(attempt.case_id, []).append(attempt)
    ranked = [
        (position, _shuffled(attempt), attempt)
        for group in by_case.values()
        for position, attempt in enumerate(group)
    ]
    return [attempt for *_, attempt in sorted(ranked, key=lambda item: item[:2])[:size]]


def _shuffled(attempt: Attempt) -> str:
    return hashlib.sha256(attempt.key.encode()).hexdigest()


def label_attempt(case: Case, attempt: Attempt) -> Grade:
    """Show one report with everything needed to judge it, then ask the five questions."""
    _heading(f"Case {attempt.key}: the log")
    click.echo(case.error_log)
    _heading("What a good report says")
    click.echo(f"{case.expect}\n(expected status: {case.expected_status})")
    _show_report(attempt.report)
    _heading("Your answers")
    answers = {
        name: click.confirm(field.description, default=None)  # Enter alone is not an answer
        for name, field in Grade.model_fields.items()
        if field.annotation is bool
    }
    note = click.prompt("Note (optional)", default="", show_default=False)
    return Grade(**answers, note=note)


def _show_report(report: Report) -> None:
    _heading(f"The report ({report.status})")
    click.echo(report.summary)
    sources = {item.id: item for item in report.evidence}
    for number, cause in enumerate(report.hypotheses, start=1):
        click.echo(f"\nCause {number}: {cause.title}\n  {cause.rationale}")
        _list("Checks", cause.verification_steps)
        for evidence_id in cause.evidence_ids:
            source = sources[evidence_id]
            click.echo(f"  Cites {source.title}:\n    {source.excerpt}")
    _list("Recommended actions", report.recommended_actions)
    _list("Missing information", report.missing_information)


def _list(title: str, items: list[str]) -> None:
    if items:
        click.echo("\n".join([f"{title}:", *(f"  - {item}" for item in items)]))


def _heading(text: str) -> None:
    click.secho(f"\n== {text} ==", bold=True)
