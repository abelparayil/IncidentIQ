"""Pydantic models for the API boundary: request validation and response DTOs."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field


def _reject_nul(value: str) -> str:
    # PostgreSQL text columns cannot store NUL; reject it here instead of failing on insert.
    if "\x00" in value:
        raise ValueError("Must not contain NUL characters")
    return value


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


# Annotated rules run left to right: length limits first, then the NUL check.
NoNul = AfterValidator(_reject_nul)
ShortText = Annotated[str, Field(min_length=1, max_length=100), NoNul]
LongText = Annotated[str, Field(min_length=1, max_length=8000), NoNul]
OptionalShortText = Annotated[ShortText | None, BeforeValidator(_blank_to_none)]
UtcDatetime = Annotated[datetime, AfterValidator(lambda value: value.astimezone(UTC))]


class RequestModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class IncidentCreate(RequestModel):
    code: Annotated[str, Field(min_length=1, max_length=40), NoNul]
    title: Annotated[str, Field(min_length=1, max_length=160), NoNul]
    service: ShortText
    environment: OptionalShortText = None
    symptoms: LongText
    root_cause: LongText
    resolution: LongText


class ListQuery(RequestModel):
    limit: Annotated[int, Field(ge=1, le=100)] = 50


class IncidentListQuery(ListQuery):
    service: OptionalShortText = None


class DocumentCreate(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=160), NoNul]
    content: Annotated[str, Field(min_length=1, max_length=30_000), NoNul]


class InvestigationCreate(RequestModel):
    error_log: LongText
    service: OptionalShortText = None
    environment: OptionalShortText = None


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # allows building this from an ORM object


class IncidentOut(ResponseModel):
    id: uuid.UUID
    code: str
    title: str
    service: str
    environment: str | None
    symptoms: str
    root_cause: str
    resolution: str
    created_at: UtcDatetime


class DocumentSummary(ResponseModel):
    id: uuid.UUID
    title: str
    embedding_model: str
    chunk_count: int
    created_at: UtcDatetime


class ChunkOut(ResponseModel):
    id: uuid.UUID
    ordinal: int
    section_label: str | None
    text: str


class DocumentOut(DocumentSummary):
    content: str
    chunks: list[ChunkOut]


class InvestigationSummary(ResponseModel):
    id: uuid.UUID
    service: str | None
    environment: str | None
    log_preview: str
    status: str
    step: str | None
    error_code: str | None
    chat_model: str
    duration_ms: int | None
    created_at: UtcDatetime


class InvestigationOut(InvestigationSummary):
    error_log: str
    prompt_version: str
    # The saved Report as it was. Not re-validated, so old reports still open if Report changes.
    result: dict[str, Any] | None
