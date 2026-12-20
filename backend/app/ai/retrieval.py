"""Read-only evidence search: semantic for runbooks, keyword for past incidents."""

import re
import uuid
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import case, or_, select

from app.ai.provider import EmbeddingProvider, embed_query
from app.extensions import db
from app.models import Document, DocumentChunk, Incident

MAX_RESULTS = 6
MAX_INCIDENTS = 3
MAX_QUERY_CHARS = 2000  # the embedding model reads at most 2,048 tokens
MAX_TERMS = 30
MAX_FIELD_CHARS = 600

# Words found in almost any log line, which would match incidents for no good reason.
_STOP_WORDS = set(
    "and are but env error failed following for from has info not other service staging "
    "system that the this was were with".split()
)


class Evidence(BaseModel):
    """One citable source. The id and excerpt always come from the database."""

    id: str  # "DOC:<chunk id>" or "INC:<incident id>"
    kind: Literal["document", "incident"]
    title: str
    source_id: str
    section: str | None
    excerpt: str


@dataclass(frozen=True)
class ChunkMatch:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    ordinal: int
    section_label: str | None
    text: str
    distance: float  # cosine distance: lower is closer. A ranking, not a confidence.


def search_chunks(provider: EmbeddingProvider, query: str, limit: int = 4) -> list[ChunkMatch]:
    distance = DocumentChunk.embedding.cosine_distance(embed_query(provider, query))
    statement = (
        select(
            DocumentChunk.id,
            Document.id,
            Document.title,
            DocumentChunk.ordinal,
            DocumentChunk.section_label,
            DocumentChunk.text,
            distance,
        )
        .join(Document)
        # Vectors from different models are not comparable, so never mix them.
        .where(Document.embedding_model == provider.model)
        .order_by(distance, DocumentChunk.id)
        .limit(max(1, min(limit, MAX_RESULTS)))
    )
    return [ChunkMatch(*row) for row in db.session.execute(statement)]


def search_knowledge_base(provider: EmbeddingProvider, query: str) -> list[Evidence]:
    return [
        Evidence(
            id=f"DOC:{match.chunk_id}",
            kind="document",
            title=match.title,
            source_id=str(match.document_id),
            section=match.section_label,
            excerpt=match.text,
        )
        for match in search_chunks(provider, query[:MAX_QUERY_CHARS])
    ]


def search_incidents(query: str, service: str | None = None) -> list[Evidence]:
    """Rank incidents by how many distinct query words appear in their title or symptoms."""
    words = re.findall(r"\w{3,}", query.lower())
    terms = [word for word in dict.fromkeys(words) if word not in _STOP_WORDS][:MAX_TERMS]
    if not terms:
        return []

    # icontains sends each term as a bound parameter; autoescape makes % and _ literal.
    matches = [
        or_(
            Incident.title.icontains(term, autoescape=True),
            Incident.symptoms.icontains(term, autoescape=True),
        )
        for term in terms
    ]
    score = sum(case((match, 1), else_=0) for match in matches)
    statement = select(Incident).where(or_(*matches))
    if service:
        statement = statement.where(Incident.service == service)
    statement = statement.order_by(score.desc(), Incident.code).limit(MAX_INCIDENTS)
    return [_incident_evidence(incident) for incident in db.session.scalars(statement)]


def _incident_evidence(incident: Incident) -> Evidence:
    parts = {
        "Symptoms": incident.symptoms,
        "Root cause": incident.root_cause,
        "Resolution": incident.resolution,
    }
    return Evidence(
        id=f"INC:{incident.id}",
        kind="incident",
        title=f"{incident.code}: {incident.title}",
        source_id=str(incident.id),
        section=None,
        excerpt="\n".join(f"{label}: {text[:MAX_FIELD_CHARS]}" for label, text in parts.items()),
    )
