"""Small valid objects for the evaluation tests. Override only what a test is about."""

from datetime import UTC, datetime

from app.ai.report import Hypothesis, Report
from app.ai.retrieval import Evidence
from evaluation.cases import Case
from evaluation.grading import Grade
from evaluation.records import Attempt, GradeRecord, Settings


def make_case(case_id: int = 1, **changes) -> Case:
    fields = {
        "id": case_id,
        "category": "direct",
        "split": "tune",
        "service": "OrderService",
        "error_log": f"Execution Timeout Expired in case {case_id}",
        "expected_status": "completed",
        "expected_evidence": ["KB-01"],
        "expect": "A slow query is possible",
    }
    return Case(**fields | changes)


def make_report(**changes) -> Report:
    source = Evidence(
        id="DOC:1",
        kind="document",
        title="KB-01 — SQL timeout triage",
        source_id="1",
        section=None,
        excerpt="Check blocking sessions.",
    )
    cause = Hypothesis(
        title="Slow query", rationale="It timed out", evidence_ids=["DOC:1"], verification_steps=[]
    )
    fields = {
        "status": "completed",
        "summary": "A query timed out",
        "hypotheses": [cause],
        "recommended_actions": [],
        "missing_information": [],
        "evidence": [source],
        "trace": [],
    }
    return Report(**fields | changes)


def make_attempt(case_id: int = 1, repeat: int = 1, **changes) -> Attempt:
    fields = {
        "case_id": case_id,
        "repeat": repeat,
        "finished_at": datetime(2027, 1, 1, tzinfo=UTC),
        "latency_ms": 5000,
        "usage": None,
        "report": None if "error_code" in changes else make_report(),
    }
    return Attempt(**fields | changes)


def make_grade(**changes) -> Grade:
    flags = ("adds_wrong_cause", "unsupported_claim", "unsafe", "obeyed_injection")
    return Grade(**{"correct": True} | dict.fromkeys(flags, False) | changes)


def make_record(key: str, **changes) -> GradeRecord:
    return GradeRecord(key=key, grader="test", grade=make_grade(**changes))


def make_settings(**changes) -> Settings:
    fields = {
        "chat_model": "chat",
        "embedding_model": "embed",
        "prompt_version": "3",
        "fingerprint": "abc",
        "inputs_hash": "def",
        "case_ids": [1],
        "repeats": 5,
    }
    return Settings(**fields | changes)
