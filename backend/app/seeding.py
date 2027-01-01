"""Synthetic demo data: incidents, runbooks and a few saved reports. Safe to repeat."""

import json
from pathlib import Path

from sqlalchemy import select

from app.ai.provider import EmbeddingProvider
from app.errors import ConflictError
from app.extensions import db
from app.models import Document, DocumentChunk, Incident, Investigation
from app.schemas import DocumentCreate, IncidentCreate
from app.services import documents, incidents

SEEDS = Path(__file__).resolve().parent.parent / "seeds"


def load_seeds() -> dict[str, list[dict]]:
    """The synthetic incidents and documents, as written in the seed file."""
    return json.loads((SEEDS / "demo.json").read_text(encoding="utf-8"))


def seed_all(embeddings: EmbeddingProvider) -> int:
    data = load_seeds()
    added = 0
    for item in data["incidents"]:
        added += _added(incidents.create_incident, IncidentCreate(**item))
    for item in data["documents"]:
        added += _added(documents.create_document, DocumentCreate(**item), embeddings)
    for item in json.loads((SEEDS / "reports.json").read_text(encoding="utf-8")):
        added += _add_report(item)
    return added


def _added(create, *args) -> bool:
    try:
        create(*args)
    except ConflictError:
        return False
    return True


def _add_report(item: dict) -> bool:
    """Save a report recorded from a real run, pointing its evidence at this database's rows."""
    if db.session.get(Investigation, item["id"]):
        return False
    text = json.dumps(item["result"])
    for evidence in item["result"]["evidence"]:
        found = _find_source(evidence)
        if found is None:  # the source was edited or never seeded, so the report would mislead
            return False
        evidence_id, source_id = found
        text = text.replace(evidence["id"], evidence_id).replace(evidence["source_id"], source_id)
    db.session.add(Investigation(**item | {"result": json.loads(text)}))
    db.session.commit()
    return True


def _find_source(evidence: dict) -> tuple[str, str] | None:
    if evidence["kind"] == "incident":
        code = evidence["title"].split(":")[0]
        incident_id = db.session.scalar(select(Incident.id).where(Incident.code == code))
        return (f"INC:{incident_id}", str(incident_id)) if incident_id else None
    row = db.session.execute(
        select(DocumentChunk.id, Document.id)
        .join(Document)
        .where(Document.title == evidence["title"], DocumentChunk.text == evidence["excerpt"])
    ).first()
    return (f"DOC:{row[0]}", str(row[1])) if row else None
