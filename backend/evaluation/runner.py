"""Run each case several times and save every attempt as soon as it finishes."""

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import select

from app.ai.chat import ChatProvider
from app.ai.chunking import split_text
from app.ai.provider import EmbeddingProvider
from app.ai.usage import measure_usage
from app.ai.workflow import investigate
from app.errors import AppError
from app.extensions import db
from app.models import Document, Incident
from app.schemas import DocumentCreate, IncidentCreate
from app.seeding import load_seeds
from evaluation.cases import Case
from evaluation.records import Attempt, RunStore

MAX_OUTAGES_IN_A_ROW = 3  # by then the quota is probably spent, so stop and resume later


class CorpusMismatch(Exception):
    """The database does not hold exactly the seed data, so scores would not be comparable."""


class RunResult(NamedTuple):
    done: int  # attempts finished by this call, not counting outages
    remaining: int
    stopped_by_outage: bool


def run_attempts(
    store: RunStore,
    cases: list[Case],
    repeats: int,
    embeddings: EmbeddingProvider,
    chat: ChatProvider,
    *,
    limit: int | None = None,
    pause_seconds: float,
    on_attempt: Callable[[Attempt], None] = lambda attempt: None,
) -> RunResult:
    """Do what is still missing. Every case runs once before any repeats, so partial runs help."""
    finished = {key for key, attempt in store.attempts().items() if not attempt.is_outage}
    everything = [(case, repeat) for repeat in range(1, repeats + 1) for case in cases]
    todo = [(case, repeat) for case, repeat in everything if f"{case.id}-{repeat}" not in finished]
    done = outages_in_a_row = 0
    for index, (case, repeat) in enumerate(todo[:limit]):
        if index:
            time.sleep(pause_seconds)
        attempt = _run_once(case, repeat, embeddings, chat)
        store.add_attempt(attempt)
        on_attempt(attempt)
        if attempt.is_outage:
            outages_in_a_row += 1
            if outages_in_a_row == MAX_OUTAGES_IN_A_ROW:
                break
        else:
            outages_in_a_row = 0
            done += 1
    stopped = outages_in_a_row == MAX_OUTAGES_IN_A_ROW
    return RunResult(done, len(todo) - done, stopped)


def _run_once(
    case: Case, repeat: int, embeddings: EmbeddingProvider, chat: ChatProvider
) -> Attempt:
    report = error_code = cause = None
    started = time.perf_counter()
    with measure_usage() as used:
        try:
            report = investigate(case.error_log, case.service, embeddings, chat)
        except AppError as exc:
            db.session.rollback()
            error_code, cause = exc.code, _describe(exc)
    return Attempt(
        case_id=case.id,
        repeat=repeat,
        finished_at=datetime.now(UTC),
        latency_ms=round((time.perf_counter() - started) * 1000),
        usage=used(),
        report=report,
        error_code=error_code,
        cause=cause,
    )


def _describe(error: AppError) -> str:
    """Our own message, plus the provider's error type and HTTP code but never its text.

    Run files are committed, and a provider's message can repeat the API key.
    """
    source = error.__cause__
    if source is None:
        return error.message
    details = [type(source).__name__]
    while source:
        if isinstance(code := getattr(source, "code", None), int):
            details.append(str(code))
            break
        source = source.__cause__
    return f"{error.message} ({', '.join(details)})"


def check_corpus(embeddings: EmbeddingProvider) -> None:
    """Refuse a database whose runbooks or incidents differ from the seed data."""
    seeds = load_seeds()
    # Keyed by title and content, because titles alone are not unique.
    wanted = {
        (item.title, item.content): (embeddings.model, [p.text for p in split_text(item.content)])
        for item in (DocumentCreate(**fields) for fields in seeds["documents"])
    }
    wanted |= {
        (item.code,): item.model_dump()
        for item in (IncidentCreate(**fields) for fields in seeds["incidents"])
    }
    stored = {
        (item.title, item.content): (item.embedding_model, [chunk.text for chunk in item.chunks])
        for item in db.session.scalars(select(Document))
    }
    stored |= {
        (item.code,): {name: getattr(item, name) for name in IncidentCreate.model_fields}
        for item in db.session.scalars(select(Incident))
    }
    different = sorted({key[0] for key in wanted | stored if wanted.get(key) != stored.get(key)})
    if different:
        raise CorpusMismatch(
            f"The database does not match the seed data: {', '.join(different)}. "
            "Use a database with only the seed data, indexed with the current AI_PROVIDER."
        )
