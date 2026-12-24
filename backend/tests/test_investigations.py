import uuid
from collections.abc import Iterator

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.ai.chat import MockChat, ToolRequest
from app.ai.provider import MockEmbeddings
from app.ai.report import ModelReport, Report
from app.ai.tools import KNOWLEDGE_BASE, SIMILAR_INCIDENTS
from app.ai.workflow import investigate
from app.errors import InvalidModelOutputError, ProviderUnavailableError
from app.extensions import db
from app.models import Investigation

URL = "/api/investigations"
LOG = "SqlException: Execution Timeout Expired"


class ToolChat(MockChat):
    """Requests exactly the given tools."""

    def __init__(self, *requests: ToolRequest) -> None:
        self.requests = list(requests)

    def choose_tools(self, system, prompt, tools) -> list[ToolRequest]:
        return self.requests


class FailingChat(MockChat):
    def __init__(self, step: str, error: Exception) -> None:
        self.step, self.error = step, error

    def choose_tools(self, system, prompt, tools) -> list[ToolRequest]:
        if self.step == "choose_tools":
            raise self.error
        return super().choose_tools(system, prompt, tools)

    def write_report(self, system, prompt) -> ModelReport:
        raise self.error


@pytest.fixture
def stored(client: FlaskClient) -> FlaskClient:
    runbook = {"title": "Timeouts", "content": "Check blocking sessions."}
    incident = {
        "code": "INC-1",
        "title": "Order query timeout",
        "service": "OrderService",
        "symptoms": "Execution timeout",
        "root_cause": "Missing index",
        "resolution": "Added index",
    }
    assert client.post("/api/documents", json=runbook).status_code == 201
    assert client.post("/api/incidents", json=incident).status_code == 201
    return client


@pytest.fixture
def use_chat(app: Flask) -> Iterator:
    original = app.extensions["chat"]
    yield lambda chat: app.extensions.update(chat=chat)
    app.extensions["chat"] = original


def run(app: Flask, *requests: ToolRequest) -> Report:
    with app.app_context():
        return investigate(LOG, None, MockEmbeddings(), ToolChat(*requests))


def outcomes(report: Report) -> list[tuple[str, str, bool]]:
    return [(step.tool, step.outcome, step.fallback) for step in report.trace]


def test_only_the_chosen_tool_runs(stored: FlaskClient, app: Flask) -> None:
    args = {"query": "execution timeout", "service": "OrderService"}
    report = run(app, ToolRequest(SIMILAR_INCIDENTS, args))
    assert outcomes(report) == [(SIMILAR_INCIDENTS, "ok", False)]
    assert report.trace[0].query == "execution timeout"
    assert report.trace[0].result_count == 1
    assert [item.kind for item in report.evidence] == ["incident"]


def test_each_tool_runs_at_most_once(stored: FlaskClient, app: Flask) -> None:
    request = ToolRequest(KNOWLEDGE_BASE, {"query": "timeout"})
    report = run(app, *[request] * 50)
    assert [step.outcome for step in report.trace] == ["ok"] + ["duplicate"] * 9
    assert len(report.evidence) == 1


@pytest.mark.parametrize(
    ("name", "args", "outcome"),
    [
        ("run_sql", {"query": "DROP TABLE incidents"}, "unknown_tool"),
        (KNOWLEDGE_BASE, {}, "invalid_arguments"),
        (KNOWLEDGE_BASE, {"query": "  "}, "invalid_arguments"),
        (KNOWLEDGE_BASE, {"query": "x" * 2001}, "invalid_arguments"),
        (KNOWLEDGE_BASE, {"query": "bad\x00"}, "invalid_arguments"),
        (SIMILAR_INCIDENTS, {"query": "timeout", "sql": "SELECT 1"}, "invalid_arguments"),
    ],
)
def test_bad_requests_are_rejected_then_runbooks_searched(
    stored: FlaskClient, app: Flask, name: str, args: dict, outcome: str
) -> None:
    report = run(app, ToolRequest(name, args))
    assert outcomes(report) == [(name, outcome, False), (KNOWLEDGE_BASE, "ok", True)]
    assert report.status == "completed"


def test_fallback_when_model_requests_nothing(stored: FlaskClient, app: Flask) -> None:
    assert outcomes(run(app)) == [(KNOWLEDGE_BASE, "ok", True)]


def test_investigation_is_saved_and_reopens(stored: FlaskClient) -> None:
    body = {"error_log": f"  {LOG}  ", "service": "OrderService", "environment": " "}
    response = stored.post(URL, json=body)
    assert response.status_code == 201
    saved = response.json
    assert saved["status"] == "completed"
    assert saved["error_log"] == LOG and saved["environment"] is None
    assert saved["chat_model"] == "mock-chat-v1"
    assert len(saved["result"]["trace"]) == 2
    cited = saved["result"]["hypotheses"][0]["evidence_ids"][0]
    assert cited in {item["id"] for item in saved["result"]["evidence"]}

    assert stored.get(f"{URL}/{saved['id']}").json == saved
    [summary] = stored.get(URL).json["items"]
    assert summary["id"] == saved["id"] and "result" not in summary


def test_insufficient_evidence_is_saved(client: FlaskClient) -> None:
    response = client.post(URL, json={"error_log": "QZX-999 status X7"})
    assert response.status_code == 201
    assert response.json["status"] == "insufficient_evidence"
    assert response.json["result"]["missing_information"]


@pytest.mark.parametrize(
    ("step", "error", "status"),
    [
        ("choose_tools", ProviderUnavailableError("down"), 503),
        ("write_report", ProviderUnavailableError("down"), 503),
        ("write_report", InvalidModelOutputError("bad"), 502),
    ],
)
def test_model_failure_is_saved_as_failed(
    stored: FlaskClient, use_chat, step: str, error: Exception, status: int
) -> None:
    use_chat(FailingChat(step, error))
    response = stored.post(URL, json={"error_log": LOG})
    assert response.status_code == status
    saved = stored.get(f"{URL}/{response.json['error']['details']['investigation_id']}").json
    assert saved["status"] == "failed" and saved["result"] is None
    assert saved["error_code"] == response.json["error"]["code"]


@pytest.mark.parametrize(
    "body", [{}, {"error_log": "  "}, {"error_log": "x" * 8001}, {"error_log": "a", "x": 1}]
)
def test_invalid_input_is_rejected_and_not_saved(client: FlaskClient, body: dict) -> None:
    assert client.post(URL, json=body).status_code == 422
    assert client.get(URL).json["items"] == []


def test_unknown_investigation_returns_404(client: FlaskClient) -> None:
    assert client.get(f"{URL}/{uuid.uuid4()}").status_code == 404


def steps(app: Flask) -> list[str]:
    seen: list[str] = []
    with app.app_context():
        investigate(LOG, None, MockEmbeddings(), MockChat(), on_step=seen.append)
    return seen


def test_steps_are_reported_in_order(stored: FlaskClient, app: Flask) -> None:
    assert steps(app) == [
        "choosing_searches",
        "searching_runbooks",
        "searching_incidents",
        "writing_report",
    ]


def test_no_evidence_skips_writing_step(client: FlaskClient, app: Flask) -> None:
    assert "writing_report" not in steps(app)


def add_row(app: Flask, **values) -> uuid.UUID:
    fields = {"error_log": LOG, "status": "queued", "chat_model": "m", "prompt_version": "v"}
    with app.app_context():
        row = Investigation(**fields | values)
        db.session.add(row)
        db.session.commit()
        return row.id


def test_queued_row_can_be_saved(client: FlaskClient, app: Flask) -> None:
    saved = client.get(f"{URL}/{add_row(app)}").json
    assert saved["status"] == "queued"
    assert saved["step"] is None and saved["duration_ms"] is None
