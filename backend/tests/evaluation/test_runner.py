from collections.abc import Callable

import pytest
from builders import make_case, make_settings
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import delete, update

from app.ai.chat import MockChat
from app.ai.provider import MockEmbeddings
from app.errors import AppError, InvalidModelOutputError, ProviderUnavailableError
from app.extensions import db
from app.models import Document, DocumentChunk, Incident
from app.seeding import seed_all
from evaluation.records import RunStore
from evaluation.runner import CorpusMismatch, RunResult, check_corpus, run_attempts

CASES = [make_case(1), make_case(2)]
DOWN = ProviderUnavailableError("down")


class FlakyChat(MockChat):
    """Raises the given errors in turn (None means work normally), then always works."""

    def __init__(self, *outcomes: AppError | None) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    def choose_tools(self, system, prompt, tools):
        self.calls += 1
        if self.outcomes and (error := self.outcomes.pop(0)):
            raise error
        return super().choose_tools(system, prompt, tools)


@pytest.fixture
def store(tmp_path) -> RunStore:
    store = RunStore(tmp_path / "run")
    store.open(make_settings())
    return store


@pytest.fixture
def run(client: FlaskClient, app: Flask, store: RunStore) -> Callable[..., RunResult]:
    def start(chat: MockChat, repeats: int = 3, **options) -> RunResult:
        with app.app_context():
            return run_attempts(
                store, CASES, repeats, MockEmbeddings(), chat, pause_seconds=0, **options
            )

    return start


def test_every_case_runs_once_before_any_repeats(run, store: RunStore) -> None:
    assert run(MockChat()) == RunResult(done=6, remaining=0, stopped_by_outage=False)
    assert list(store.attempts()) == ["1-1", "2-1", "1-2", "2-2", "1-3", "2-3"]


def test_a_second_call_continues_without_repeating(run, store: RunStore) -> None:
    assert run(MockChat(), limit=2) == RunResult(done=2, remaining=4, stopped_by_outage=False)
    chat = FlakyChat()
    assert run(chat).remaining == 0
    assert chat.calls == 4


def test_an_outage_is_saved_then_retried(run, store: RunStore) -> None:
    assert run(FlakyChat(DOWN), repeats=1) == RunResult(1, 1, False)
    assert store.attempts()["1-1"].is_outage
    assert run(MockChat(), repeats=1) == RunResult(1, 0, False)
    assert store.attempts()["1-1"].report


def test_three_outages_in_a_row_stop_the_run(run, store: RunStore) -> None:
    result = run(FlakyChat(DOWN, DOWN, None, DOWN, DOWN, DOWN))
    assert result == RunResult(done=1, remaining=5, stopped_by_outage=True)
    assert len(store.attempts()) == 6


def test_invalid_model_output_is_a_result_not_an_outage(run, store: RunStore) -> None:
    assert run(FlakyChat(InvalidModelOutputError("bad")), repeats=1) == RunResult(2, 0, False)
    assert store.attempts()["1-1"].error_code == "INVALID_MODEL_OUTPUT"


def test_provider_messages_are_never_saved(run, store: RunStore) -> None:
    """Run files are committed, and a provider's message can repeat the API key."""

    class ProviderError(Exception):
        code = 403

    down = ProviderUnavailableError("The AI model is unavailable.")
    down.__cause__ = RuntimeError("wrapped: api_key:AIzaSecret")
    down.__cause__.__cause__ = ProviderError("Consumer api_key:AIzaSecret suspended")
    run(FlakyChat(down), repeats=1)
    assert "AIza" not in store.attempts_file.read_text()
    assert store.attempts()["1-1"].cause == "The AI model is unavailable. (RuntimeError, 403)"


def test_programming_errors_are_not_hidden(run) -> None:
    class BrokenChat(MockChat):
        def choose_tools(self, system, prompt, tools):
            raise TypeError("bug")

    with pytest.raises(TypeError):
        run(BrokenChat())


def test_seeded_database_is_accepted(client: FlaskClient, app: Flask) -> None:
    with app.app_context():
        seed_all(MockEmbeddings())
        check_corpus(MockEmbeddings())


@pytest.mark.parametrize(
    "change",
    [
        delete(Document).where(Document.title.startswith("KB-01")),
        update(Document).values(content="Edited"),
        update(Document).values(embedding_model="another"),
        update(DocumentChunk).values(text="Split by older code"),
        delete(Incident).where(Incident.code == "INC-0019"),
        update(Incident).values(root_cause="Edited"),
    ],
    ids=["missing", "edited", "other-model", "old-chunks", "no-incident", "edited-incident"],
)
def test_a_different_knowledge_base_is_refused(client: FlaskClient, app: Flask, change) -> None:
    with app.app_context():
        seed_all(MockEmbeddings())
        db.session.execute(change)
        db.session.commit()
        with pytest.raises(CorpusMismatch):
            check_corpus(MockEmbeddings())


@pytest.mark.parametrize("title", ["Mine", "KB-01 — SQL timeout triage"])
def test_an_extra_document_is_refused(client: FlaskClient, app: Flask, title: str) -> None:
    created = client.post("/api/documents", json={"title": title, "content": "Extra runbook"})
    assert created.status_code == 201
    with app.app_context():
        seed_all(MockEmbeddings())
        with pytest.raises(CorpusMismatch):
            check_corpus(MockEmbeddings())
