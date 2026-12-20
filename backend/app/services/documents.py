"""Document use cases: ingest (split, embed, save), list, read, and reindex."""

import hashlib
import uuid
from collections.abc import Sequence

from psycopg.errors import UniqueViolation
from sqlalchemy import Row, func, select
from sqlalchemy.exc import IntegrityError

from app.ai.chunking import split_text
from app.ai.provider import EmbeddingProvider, embed_chunks
from app.errors import ConflictError, NotFoundError
from app.extensions import db
from app.models import Document, DocumentChunk
from app.schemas import DocumentCreate


def create_document(data: DocumentCreate, provider: EmbeddingProvider) -> Document:
    """Save a document with all of its chunks, or nothing at all."""
    content = data.content.replace("\r\n", "\n").replace("\r", "\n")
    content_hash = hashlib.sha256(content.encode()).hexdigest()

    # Cheap early check, to avoid paying for embeddings. The UNIQUE constraint is the guarantee.
    duplicate = db.session.scalar(select(Document.id).where(Document.content_hash == content_hash))
    db.session.rollback()  # end the read transaction before a slow network call
    if duplicate:
        raise _duplicate_content()

    document = Document(
        title=data.title,
        content=content,
        content_hash=content_hash,
        embedding_model=provider.model,
        chunks=_build_chunks(content, provider),
    )
    db.session.add(document)
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        if isinstance(exc.orig, UniqueViolation):
            raise _duplicate_content() from exc
        raise
    return document


def list_documents(limit: int) -> Sequence[Row]:
    statement = (
        select(
            Document.id,
            Document.title,
            Document.embedding_model,
            Document.created_at,
            func.count(DocumentChunk.id).label("chunk_count"),
        )
        .join(DocumentChunk)
        .group_by(Document.id)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(limit)
    )
    return db.session.execute(statement).all()


def get_document(document_id: uuid.UUID) -> Document:
    document = db.session.get(Document, document_id)
    if document is None:
        raise NotFoundError("Document not found")
    return document


def reindex_documents(provider: EmbeddingProvider) -> int:
    """Re-embed documents that were indexed with a different model. Commits one at a time."""
    statement = select(Document).where(Document.embedding_model != provider.model)
    documents = db.session.scalars(statement).all()
    for document in documents:
        vectors = embed_chunks(provider, [chunk.text for chunk in document.chunks])
        for chunk, vector in zip(document.chunks, vectors, strict=True):
            chunk.embedding = vector
        document.embedding_model = provider.model
        db.session.commit()
    return len(documents)


def _build_chunks(content: str, provider: EmbeddingProvider) -> list[DocumentChunk]:
    pieces = split_text(content)
    vectors = embed_chunks(provider, [piece.text for piece in pieces])
    return [
        DocumentChunk(
            ordinal=ordinal,
            section_label=piece.section_label,
            text=piece.text,
            embedding=vector,
        )
        for ordinal, (piece, vector) in enumerate(zip(pieces, vectors, strict=True))
    ]


def _duplicate_content() -> ConflictError:
    return ConflictError(
        "A document with this content already exists", {"content": "Already in use"}
    )
