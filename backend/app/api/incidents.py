"""Incident routes: parse input, call the service, shape the response."""

import uuid

from flask import Blueprint, request

from app.models import Incident
from app.schemas import IncidentCreate, IncidentListQuery, IncidentOut
from app.services import incidents as service

bp = Blueprint("incidents", __name__, url_prefix="/api/incidents")


def _to_json(incident: Incident) -> dict[str, object]:
    return IncidentOut.model_validate(incident).model_dump(mode="json")


@bp.get("")
def list_incidents() -> dict[str, object]:
    query = IncidentListQuery.model_validate(request.args.to_dict())
    return {"items": [_to_json(incident) for incident in service.list_incidents(query)]}


@bp.post("")
def create_incident() -> tuple[dict[str, object], int]:
    data = IncidentCreate.model_validate(request.get_json())
    return _to_json(service.create_incident(data)), 201


@bp.get("/<uuid:incident_id>")
def get_incident(incident_id: uuid.UUID) -> dict[str, object]:
    return _to_json(service.get_incident(incident_id))
