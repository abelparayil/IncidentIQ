"""SQLAlchemy ORM models (database shape only; API shapes live in schemas.py)."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

# Fixed by the database column. Changing it needs a migration and a full reindex.
EMBEDDING_DIM = 768


class Incident(db.Model):
    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    title: Mapped[str] = mapped_column(String(160))
    service: Mapped[str] = mapped_column(String(100))
    environment: Mapped[str | None] = mapped_column(String(100))
    symptoms: Mapped[str] = mapped_column(Text)
    root_cause: Mapped[str] = mapped_column(Text)
    resolution: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(db.Model):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(160))
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True)
    embedding_model: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        order_by="DocumentChunk.ordinal", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)


class DocumentChunk(db.Model):
    __tablename__ = "document_chunks"
    # The constraint's index starts with document_id, so it also covers foreign key lookups.
    __table_args__ = (UniqueConstraint("document_id", "ordinal"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    ordinal: Mapped[int]
    section_label: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    # deferred: not loaded from the database unless something reads it.
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), deferred=True)


class Investigation(db.Model):
    __tablename__ = "investigations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'insufficient_evidence', 'failed')",
            name="status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    service: Mapped[str | None] = mapped_column(String(100))
    environment: Mapped[str | None] = mapped_column(String(100))
    error_log: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30))
    step: Mapped[str | None] = mapped_column(String(30))  # progress while running
    # A snapshot, evidence text included, so old reports survive later data changes.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error_code: Mapped[str | None] = mapped_column(String(50))
    chat_model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(20))
    duration_ms: Mapped[int | None]  # null until the run ends
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # by a worker
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def log_preview(self) -> str:
        return self.error_log[:160]
