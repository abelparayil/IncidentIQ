"""Incident use cases. Each write function owns its transaction (commit/rollback)."""

import uuid

from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.errors import ConflictError, NotFoundError
from app.extensions import db
from app.models import Incident
from app.schemas import IncidentCreate, IncidentListQuery


def create_incident(data: IncidentCreate) -> Incident:
    incident = Incident(**data.model_dump())
    db.session.add(incident)
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        # Rely on the UNIQUE constraint: a "does it exist?" query first would be a race.
        if isinstance(exc.orig, UniqueViolation):
            raise ConflictError(
                "An incident with this code already exists", {"code": "Already in use"}
            ) from exc
        raise
    return incident


def list_incidents(query: IncidentListQuery) -> list[Incident]:
    statement = select(Incident)
    if query.service:
        statement = statement.where(Incident.service == query.service)
    statement = statement.order_by(Incident.created_at.desc(), Incident.id).limit(query.limit)
    return list(db.session.scalars(statement))


def get_incident(incident_id: uuid.UUID) -> Incident:
    incident = db.session.get(Incident, incident_id)
    if incident is None:
        raise NotFoundError("Incident not found")
    return incident
