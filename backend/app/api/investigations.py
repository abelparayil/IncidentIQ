"""Investigation routes. POST queues the work; a worker process does it."""

import uuid

from flask import Blueprint, current_app, request

from app.models import Investigation
from app.schemas import InvestigationCreate, InvestigationOut, InvestigationSummary, ListQuery
from app.services import investigations as service

bp = Blueprint("investigations", __name__, url_prefix="/api/investigations")


def _to_json(record: Investigation) -> dict[str, object]:
    return InvestigationOut.model_validate(record).model_dump(mode="json")


@bp.post("")
def create_investigation() -> tuple[dict[str, object], int]:
    data = InvestigationCreate.model_validate(request.get_json())
    ext = current_app.extensions
    limit = current_app.config.get("DAILY_INVESTIGATION_LIMIT")
    record = service.queue_investigation(data, ext["chat"].model, ext["queue"], limit)
    return _to_json(record), 202  # accepted: poll GET /<id> for progress


@bp.get("")
def list_investigations() -> dict[str, object]:
    query = ListQuery.model_validate(request.args.to_dict())
    records = service.list_investigations(query)
    return {
        "items": [
            InvestigationSummary.model_validate(record).model_dump(mode="json")
            for record in records
        ]
    }


@bp.get("/<uuid:investigation_id>")
def get_investigation(investigation_id: uuid.UUID) -> dict[str, object]:
    return _to_json(service.get_investigation(investigation_id))
