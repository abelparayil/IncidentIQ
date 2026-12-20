"""Run an investigation and save the outcome, including expected failures."""

import time
import uuid

from sqlalchemy import select

from app.ai.chat import ChatProvider
from app.ai.prompts import PROMPT_VERSION
from app.ai.provider import EmbeddingProvider
from app.ai.workflow import investigate
from app.errors import AppError, NotFoundError
from app.extensions import db
from app.models import Investigation
from app.schemas import InvestigationCreate, ListQuery


def create_investigation(
    data: InvestigationCreate, embeddings: EmbeddingProvider, chat: ChatProvider
) -> Investigation:
    record = Investigation(
        **data.model_dump(), chat_model=chat.model, prompt_version=PROMPT_VERSION
    )
    started = time.perf_counter()
    try:
        report = investigate(data.error_log, data.service, embeddings, chat)
    except AppError as exc:
        record.status, record.error_code = "failed", exc.code
        _save(record, started)
        exc.details["investigation_id"] = str(record.id)
        raise  # the client still gets the 502 or 503
    record.status, record.result = report.status, report.model_dump(mode="json")
    _save(record, started)
    return record


def _save(record: Investigation, started: float) -> None:
    record.duration_ms = round((time.perf_counter() - started) * 1000)
    db.session.add(record)
    db.session.commit()


def list_investigations(query: ListQuery) -> list[Investigation]:
    statement = (
        select(Investigation)
        .order_by(Investigation.created_at.desc(), Investigation.id)
        .limit(query.limit)
    )
    return list(db.session.scalars(statement))


def get_investigation(investigation_id: uuid.UUID) -> Investigation:
    record = db.session.get(Investigation, investigation_id)
    if record is None:
        raise NotFoundError("Investigation not found")
    return record
