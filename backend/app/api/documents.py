"""Document routes."""

import uuid

from flask import Blueprint, current_app, request

from app.schemas import DocumentCreate, DocumentOut, DocumentSummary, ListQuery
from app.services import documents as service

bp = Blueprint("documents", __name__, url_prefix="/api/documents")


@bp.get("")
def list_documents() -> dict[str, object]:
    query = ListQuery.model_validate(request.args.to_dict())
    rows = service.list_documents(query.limit)
    return {"items": [DocumentSummary.model_validate(row).model_dump(mode="json") for row in rows]}


@bp.post("")
def create_document() -> tuple[dict[str, object], int]:
    data = DocumentCreate.model_validate(request.get_json())
    document = service.create_document(data, current_app.extensions["embeddings"])
    return DocumentSummary.model_validate(document).model_dump(mode="json"), 201


@bp.get("/<uuid:document_id>")
def get_document(document_id: uuid.UUID) -> dict[str, object]:
    return DocumentOut.model_validate(service.get_document(document_id)).model_dump(mode="json")
