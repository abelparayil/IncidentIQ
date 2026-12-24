import json
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import seeding
from app.ai.provider import MockEmbeddings
from app.config import ConfigError, load_config
from app.web import register_web

URL = "/api/investigations"
CODE = "a-long-demo-code-123"


@pytest.fixture
def settings(app: Flask, monkeypatch: pytest.MonkeyPatch):
    return lambda **values: [monkeypatch.setitem(app.config, *pair) for pair in values.items()]


def test_access_code_protects_everything_but_health(client: FlaskClient, settings) -> None:
    settings(DEMO_ACCESS_CODE=CODE)
    assert client.get("/api/health").status_code == 200
    for headers in ({}, {"X-Access-Code": "wrong"}, {"X-Access-Code": CODE + "x"}):
        response = client.get(URL, headers=headers)
        assert response.status_code == 401
        assert response.json["error"]["code"] == "ACCESS_CODE_REQUIRED"
        assert client.post(URL, json={"error_log": "x"}, headers=headers).status_code == 401
    assert client.get(URL, headers={"X-Access-Code": CODE}).status_code == 200


def test_daily_limit_stops_new_runs_only(client: FlaskClient, settings) -> None:
    settings(DAILY_INVESTIGATION_LIMIT=1)
    assert client.post(URL, json={"error_log": "first"}).status_code == 202
    response = client.post(URL, json={"error_log": "second"})
    assert response.status_code == 429
    assert response.json["error"]["code"] == "DAILY_LIMIT_REACHED"
    assert len(client.get(URL).json["items"]) == 1


def test_hosted_config_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db?sslmode=require")
    monkeypatch.setenv("DEMO_ACCESS_CODE", "")
    monkeypatch.delenv("RENDER", raising=False)
    uri = load_config()["SQLALCHEMY_DATABASE_URI"]
    assert uri == "postgresql+psycopg://u:p@host/db?sslmode=require"
    monkeypatch.setenv("RENDER", "true")
    for code in ("", "short"):
        monkeypatch.setenv("DEMO_ACCESS_CODE", code)
        with pytest.raises(ConfigError):
            load_config()
    monkeypatch.setenv("DEMO_ACCESS_CODE", CODE)
    assert load_config()["DEMO_ACCESS_CODE"] == CODE


def test_seeded_reports_cite_rows_in_this_database(client: FlaskClient, app: Flask) -> None:
    reports = json.loads((seeding.SEEDS / "reports.json").read_text(encoding="utf-8"))
    with app.app_context():
        assert seeding.seed_all(MockEmbeddings()) == 13 + len(reports)
        assert seeding.seed_all(MockEmbeddings()) == 0
    for report in reports:
        result = client.get(f"{URL}/{report['id']}").json["result"]
        ids = {item["id"] for item in result["evidence"]}
        assert {cited for h in result["hypotheses"] for cited in h["evidence_ids"]} <= ids
        for item in result["evidence"]:
            if item["kind"] == "document":
                document = client.get(f"/api/documents/{item['source_id']}").json
                assert item["id"] in {f"DOC:{chunk['id']}" for chunk in document["chunks"]}


def test_web_app_and_api_share_an_address(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<p>app</p>")
    (tmp_path / "main.js").write_text("js")
    (tmp_path.parent / "secret.txt").write_text("secret")
    app = Flask(__name__, static_folder=None)
    register_web(app, tmp_path)
    client = app.test_client()
    assert client.get("/main.js").text == "js"
    for path in ("/", "/history/123", "/../secret.txt", "/%2e%2e/secret.txt"):
        assert client.get(path).text == "<p>app</p>"
    assert client.get("/api/unknown").status_code == 404
