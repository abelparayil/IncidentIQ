import uuid

import pytest
from flask.testing import FlaskClient

from app.services import incidents as service

VALID = {
    "code": "INC-TEST-1",
    "title": "Order timeout",
    "service": "OrderService",
    "symptoms": "SQL timeout on checkout",
    "root_cause": "Blocked queries",
    "resolution": "Shortened the transaction",
}


def test_health(client: FlaskClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_created_incident_can_be_read_back(client: FlaskClient) -> None:
    created = client.post("/api/incidents", json=VALID | {"title": "  Order timeout  "})
    assert created.status_code == 201
    assert created.json["title"] == "Order timeout"
    assert created.json["environment"] is None
    assert created.json["created_at"].endswith("Z")

    assert client.get(f"/api/incidents/{created.json['id']}").json == created.json
    assert client.get("/api/incidents").json == {"items": [created.json]}


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"title": "   "}, "title"),
        ({"title": "x" * 161}, "title"),
        ({"symptoms": "a\x00b"}, "symptoms"),
        ({"unknown": "x"}, "unknown"),
    ],
)
def test_invalid_fields_return_422(client: FlaskClient, change: dict, field: str) -> None:
    response = client.post("/api/incidents", json=VALID | change)
    assert response.status_code == 422
    assert response.json["error"]["code"] == "VALIDATION_ERROR"
    assert field in response.json["error"]["details"]
    assert client.get("/api/incidents").json == {"items": []}


def test_blank_and_missing_fields_read_as_required(client: FlaskClient) -> None:
    response = client.post("/api/incidents", json={"code": "INC-1", "title": " "})
    details = response.json["error"]["details"]
    assert details["title"] == "Required"
    assert details["service"] == "Required"


def test_malformed_json_returns_400(client: FlaskClient) -> None:
    response = client.post("/api/incidents", data="{", content_type="application/json")
    assert response.status_code == 400
    assert response.json["error"]["code"] == "BAD_REQUEST"


def test_duplicate_code_returns_409_and_session_recovers(client: FlaskClient) -> None:
    client.post("/api/incidents", json=VALID)
    assert client.post("/api/incidents", json=VALID).status_code == 409
    assert client.post("/api/incidents", json=VALID | {"code": "INC-2"}).status_code == 201


@pytest.mark.parametrize("incident_id", [str(uuid.uuid4()), "not-a-uuid"])
def test_unknown_incident_returns_404(client: FlaskClient, incident_id: str) -> None:
    response = client.get(f"/api/incidents/{incident_id}")
    assert response.status_code == 404
    assert response.json["error"]["code"] == "NOT_FOUND"


def test_list_filters_and_limits(client: FlaskClient) -> None:
    client.post("/api/incidents", json=VALID)
    client.post("/api/incidents", json=VALID | {"code": "INC-2", "service": "Billing"})
    items = client.get("/api/incidents?service=Billing").json["items"]
    assert [item["code"] for item in items] == ["INC-2"]
    assert len(client.get("/api/incidents?limit=1").json["items"]) == 1
    assert client.get("/api/incidents?limit=101").status_code == 422


def test_unexpected_error_is_generic(client: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_query: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(service, "list_incidents", fail)
    response = client.get("/api/incidents")
    assert response.status_code == 500
    assert "secret detail" not in response.text
