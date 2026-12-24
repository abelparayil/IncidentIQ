"""Queue an investigation, run it, and save the outcome, including failures."""

import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from redis.exceptions import RedisError
from rq import Queue
from sqlalchemy import and_, func, or_, select, update

from app.ai.chat import ChatProvider
from app.ai.prompts import PROMPT_VERSION
from app.ai.provider import EmbeddingProvider
from app.ai.workflow import investigate
from app.errors import AppError, DailyLimitError, NotFoundError, QueueUnavailableError
from app.extensions import db
from app.models import Investigation
from app.schemas import InvestigationCreate, ListQuery

logger = logging.getLogger(__name__)

JOB = "app.jobs.run_investigation"  # by name, because jobs.py imports this module
JOB_TIMEOUT_SECONDS = 180  # an investigation takes about 2.5 minutes in the worst case
# Unfinished for longer than this means no worker will finish the run. Waiting is normal when
# several runs are queued, so that limit is much longer than the one for work in progress.
QUEUED_STALE_AFTER = timedelta(hours=2)
RUNNING_STALE_AFTER = timedelta(minutes=10)  # well past the job timeout


def queue_investigation(
    data: InvestigationCreate, chat_model: str, queue: Queue, daily_limit: int | None = None
) -> Investigation:
    """Save the request and hand its id to the worker. Returns without waiting."""
    if daily_limit is not None:
        _check_daily_limit(daily_limit)
    record = Investigation(
        **data.model_dump(), status="queued", chat_model=chat_model, prompt_version=PROMPT_VERSION
    )
    db.session.add(record)
    db.session.commit()  # saved before queueing, so the worker always finds the row
    try:
        queue.enqueue(JOB, str(record.id), job_timeout=JOB_TIMEOUT_SECONDS)
    except RedisError as exc:
        _update(record.id, "queued", status="failed", error_code=QueueUnavailableError.code)
        raise QueueUnavailableError(
            "The job queue is unavailable. Try again shortly.",
            {"investigation_id": str(record.id)},
        ) from exc
    return record


def run(investigation_id: uuid.UUID, embeddings: EmbeddingProvider, chat: ChatProvider) -> None:
    """Do the work for a queued investigation, and save every expected or unexpected outcome."""
    # Claim the row in one statement. If the job is delivered twice, only one claim succeeds.
    claimed = _update(
        investigation_id,
        "queued",
        status="running",
        started_at=datetime.now(UTC),
        chat_model=chat.model,  # the worker's settings are the ones actually used
        prompt_version=PROMPT_VERSION,
    )
    if not claimed:
        return
    record = db.session.get_one(Investigation, investigation_id)

    def save_step(step: str) -> None:
        _update(investigation_id, "running", step=step)

    started = time.perf_counter()
    try:
        report = investigate(record.error_log, record.service, embeddings, chat, save_step)
    except AppError as exc:
        outcome = {"status": "failed", "error_code": exc.code}
        _log_failure(exc.code, exc.__cause__, investigation_id)
    except Exception as exc:
        db.session.rollback()  # the session may be unusable after a database error
        outcome = {"status": "failed", "error_code": AppError.code}
        _log_failure(AppError.code, exc, investigation_id)
    else:
        outcome = {"status": report.status, "result": report.model_dump(mode="json")}
    duration_ms = round((time.perf_counter() - started) * 1000)
    _update(investigation_id, "running", step=None, duration_ms=duration_ms, **outcome)


def _update(investigation_id: uuid.UUID, expected_status: str, **values: object) -> bool:
    """Change a row only if it is still in the expected state. Commits, so readers see it."""
    statement = (
        update(Investigation)
        .where(Investigation.id == investigation_id, Investigation.status == expected_status)
        .values(**values)
    )
    changed = db.session.execute(statement).rowcount == 1
    db.session.commit()
    return changed


def _log_failure(code: str, cause: BaseException | None, investigation_id: uuid.UUID) -> None:
    # The type only: provider messages can echo the log that was sent.
    name = type(cause).__name__
    logger.warning("%s cause=%s investigation_id=%s", code, name, investigation_id)


def _check_daily_limit(limit: int) -> None:
    """Protects the AI quota. Simultaneous requests can exceed it slightly, which is fine here."""
    since = datetime.now(UTC) - timedelta(days=1)
    recent = select(func.count()).where(Investigation.created_at > since)
    if db.session.scalar(recent) >= limit:
        raise DailyLimitError(
            "This demo has reached its daily limit. Saved reports are still available in History."
        )


def expire_stale() -> None:
    """Fail runs that no worker will finish, for example after a crash or lost Redis data.

    Checked when runs are read, so nothing extra has to be scheduled.
    """
    now = datetime.now(UTC)
    lost = and_(
        Investigation.status == "queued", Investigation.created_at < now - QUEUED_STALE_AFTER
    )
    dead = and_(
        Investigation.status == "running", Investigation.started_at < now - RUNNING_STALE_AFTER
    )
    statement = (
        update(Investigation)
        .where(or_(lost, dead))
        .values(status="failed", error_code="INTERRUPTED", step=None)
    )
    db.session.execute(statement)
    db.session.commit()


def list_investigations(query: ListQuery) -> list[Investigation]:
    expire_stale()
    statement = (
        select(Investigation)
        .order_by(Investigation.created_at.desc(), Investigation.id)
        .limit(query.limit)
    )
    return list(db.session.scalars(statement))


def get_investigation(investigation_id: uuid.UUID) -> Investigation:
    expire_stale()
    record = db.session.get(Investigation, investigation_id)
    if record is None:
        raise NotFoundError("Investigation not found")
    return record
