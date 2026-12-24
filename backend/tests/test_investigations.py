import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from flask import Flask
from flask.testing import FlaskClient
from redis.exceptions import ConnectionError as RedisConnectionError
from rq.timeouts import JobTimeoutException
from sqlalchemy import select, update

from app import jobs
from app.ai.chat import MockChat, ToolRequest
from app.ai.provider import MockEmbeddings
from app.ai.report import ModelReport, Report
from app.ai.tools import KNOWLEDGE_BASE, SIMILAR_INCIDENTS
from app.ai.workflow import investigate
from app.errors import AppError, InvalidModelOutputError, ProviderUnavailableError
from app.extensions import db
from app.models import Investigation
from app.services import investigations as investigation_service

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


def submit(client: FlaskClient, work, **body) -> dict:
    """Post an investigation, run the worker, and return the finished record."""
    response = client.post(URL, json={"error_log": LOG} | body)
    assert response.status_code == 202
    work()
    return client.get(f"{URL}/{response.json['id']}").json


def test_post_queues_and_returns_at_once(stored: FlaskClient, app: Flask) -> None:
    response = stored.post(URL, json={"error_log": LOG})
    assert response.status_code == 202
    assert response.json["status"] == "queued" and response.json["result"] is None
    [job] = app.extensions["queue"].jobs
    assert job.args == (response.json["id"],)  # only the id goes to Redis, never the log


def test_worker_completes_queued_run(stored: FlaskClient, work) -> None:
    saved = submit(stored, work)
    assert saved["status"] == "completed" and saved["step"] is None
    assert saved["duration_ms"] >= 0


def test_running_state_is_visible(stored: FlaskClient, app: Flask, use_chat, work) -> None:
    seen = []

    class Peeking(MockChat):
        def write_report(self, system, prompt) -> ModelReport:
            # A separate connection sees only what the worker has committed.
            with db.engine.connect() as connection:
                seen.extend(connection.execute(select(Investigation.status, Investigation.step)))
            return super().write_report(system, prompt)

    use_chat(Peeking())
    submit(stored, work)
    assert seen == [("running", "writing_report")]


@pytest.mark.parametrize("error", [RuntimeError("boom"), JobTimeoutException("too slow")])
def test_unexpected_error_is_saved_as_failed(
    stored: FlaskClient, use_chat, work, error: Exception
) -> None:
    use_chat(FailingChat("write_report", error))
    saved = submit(stored, work)
    assert (saved["status"], saved["error_code"], saved["step"]) == (
        "failed",
        "INTERNAL_ERROR",
        None,
    )


def test_worker_stops_a_job_that_runs_too_long(
    stored: FlaskClient, use_chat, work, monkeypatch
) -> None:
    class Slow(MockChat):
        def write_report(self, system, prompt) -> ModelReport:
            time.sleep(5)
            return super().write_report(system, prompt)

    monkeypatch.setattr(investigation_service, "JOB_TIMEOUT_SECONDS", 1)
    use_chat(Slow())
    saved = submit(stored, work)
    assert (saved["status"], saved["error_code"]) == ("failed", "INTERNAL_ERROR")


def test_duplicate_delivery_runs_once(stored: FlaskClient, app: Flask, use_chat) -> None:
    calls = []

    class Counting(MockChat):
        def write_report(self, system, prompt) -> ModelReport:
            calls.append(1)
            return super().write_report(system, prompt)

    use_chat(Counting())
    record_id = stored.post(URL, json={"error_log": LOG}).json["id"]
    with app.app_context():
        jobs.run_investigation(record_id)
        jobs.run_investigation(record_id)
    assert len(calls) == 1


def test_worker_records_its_own_model(stored: FlaskClient, use_chat, work) -> None:
    class Other(MockChat):
        model = "other"

    response = stored.post(URL, json={"error_log": LOG})
    use_chat(Other())
    work()
    assert stored.get(f"{URL}/{response.json['id']}").json["chat_model"] == "other"


def test_queue_down_returns_503(client: FlaskClient, app: Flask, monkeypatch) -> None:
    def unreachable(*args, **kwargs):
        raise RedisConnectionError("no redis")

    monkeypatch.setattr(app.extensions["queue"], "enqueue", unreachable)
    response = client.post(URL, json={"error_log": LOG})
    assert response.status_code == 503
    assert response.json["error"]["code"] == "QUEUE_UNAVAILABLE"
    saved = client.get(f"{URL}/{response.json['error']['details']['investigation_id']}").json
    assert (saved["status"], saved["error_code"]) == ("failed", "QUEUE_UNAVAILABLE")


def test_investigation_is_saved_and_reopens(stored: FlaskClient, work) -> None:
    body = {"error_log": f"  {LOG}  ", "service": "OrderService", "environment": " "}
    saved = submit(stored, work, **body)
    assert saved["status"] == "completed"
    assert saved["error_log"] == LOG and saved["environment"] is None
    assert saved["chat_model"] == "mock-chat-v1"
    assert len(saved["result"]["trace"]) == 2
    cited = saved["result"]["hypotheses"][0]["evidence_ids"][0]
    assert cited in {item["id"] for item in saved["result"]["evidence"]}

    assert stored.get(f"{URL}/{saved['id']}").json == saved
    [summary] = stored.get(URL).json["items"]
    assert summary["id"] == saved["id"] and "result" not in summary


def test_insufficient_evidence_is_saved(client: FlaskClient, work) -> None:
    saved = submit(client, work, error_log="QZX-999 status X7")
    assert saved["status"] == "insufficient_evidence"
    assert saved["result"]["missing_information"]


@pytest.mark.parametrize(
    ("step", "error"),
    [
        ("choose_tools", ProviderUnavailableError("down")),
        ("write_report", ProviderUnavailableError("down")),
        ("write_report", InvalidModelOutputError("bad")),
    ],
)
def test_model_failure_is_saved_as_failed(
    stored: FlaskClient, use_chat, work, step: str, error: AppError
) -> None:
    use_chat(FailingChat(step, error))
    saved = submit(stored, work)
    assert saved["status"] == "failed" and saved["result"] is None
    assert saved["error_code"] == error.code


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


def minutes_ago(minutes: int) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)


def test_stale_runs_are_marked_interrupted(client: FlaskClient, app: Flask) -> None:
    lost = add_row(app, created_at=minutes_ago(121))
    waiting = add_row(app, created_at=minutes_ago(119))  # a long backlog is not a failure
    dead = add_row(
        app,
        status="running",
        step="writing_report",
        created_at=minutes_ago(30),
        started_at=minutes_ago(11),
    )
    busy = add_row(app, status="running", created_at=minutes_ago(30), started_at=minutes_ago(9))
    done = add_row(app, status="completed", created_at=minutes_ago(600))
    listed = {item["id"]: item for item in client.get(URL).json["items"]}
    for stale in (lost, dead):
        saved = listed[str(stale)]
        assert (saved["status"], saved["error_code"], saved["step"]) == (
            "failed",
            "INTERRUPTED",
            None,
        )
    assert listed[str(waiting)]["status"] == "queued"
    assert listed[str(busy)]["status"] == "running"
    assert listed[str(done)]["status"] == "completed"


def test_run_claimed_after_a_long_wait_is_not_expired(
    stored: FlaskClient, app: Flask, use_chat
) -> None:
    class Polled(MockChat):
        def write_report(self, system, prompt) -> ModelReport:
            investigation_service.expire_stale()  # what a poll during the run does
            return super().write_report(system, prompt)

    use_chat(Polled())
    record_id = add_row(app, created_at=minutes_ago(60))
    with app.app_context():
        jobs.run_investigation(str(record_id))
    assert stored.get(f"{URL}/{record_id}").json["status"] == "completed"


def test_reading_one_stale_run_expires_it(client: FlaskClient, app: Flask) -> None:
    stale = add_row(app, created_at=minutes_ago(121))
    assert client.get(f"{URL}/{stale}").json["error_code"] == "INTERRUPTED"


def test_expired_run_is_skipped_by_worker(client: FlaskClient, app: Flask, use_chat) -> None:
    use_chat(FailingChat("choose_tools", AssertionError("the model must not be called")))
    stale = add_row(app, created_at=minutes_ago(121))
    client.get(URL)
    with app.app_context():
        jobs.run_investigation(str(stale))
    assert client.get(f"{URL}/{stale}").json["error_code"] == "INTERRUPTED"


def test_late_finish_does_not_overwrite(stored: FlaskClient, app: Flask, use_chat, work) -> None:
    class Outlived(MockChat):
        def write_report(self, system, prompt) -> ModelReport:
            db.session.execute(update(Investigation).values(started_at=minutes_ago(11)))
            db.session.commit()
            investigation_service.expire_stale()
            return super().write_report(system, prompt)

    use_chat(Outlived())
    saved = submit(stored, work)
    assert (saved["status"], saved["error_code"]) == ("failed", "INTERRUPTED")
    assert saved["result"] is None
