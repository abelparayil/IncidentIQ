import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import func, select

from app.ai.chunking import CHUNK_SIZE, split_text
from app.ai.provider import MockEmbeddings
from app.ai.retrieval import search_chunks
from app.errors import ProviderUnavailableError
from app.extensions import db
from app.models import EMBEDDING_DIM, Document, DocumentChunk
from app.services.documents import reindex_documents

SQL_DOC = {"title": "SQL timeouts", "content": "Check blocking sessions and query duration."}
JWT_DOC = {"title": "JWT", "content": "Verify token expiry, issuer and audience."}


class FakeProvider(MockEmbeddings):
    """Returns whatever the test supplies, or raises it."""

    model = "fake"

    def __init__(self, result: object) -> None:
        self.result = result

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_chunks_are_bounded_exact_and_overlapping() -> None:
    sentences = [f"Step {n} checks the order database connection pool." for n in range(60)]
    content = "# Intro\n\nShort intro.\n\n## Triage\n\n" + " ".join(sentences)
    chunks = split_text(content)

    assert len(chunks) > 2
    assert all(len(chunk.text) <= CHUNK_SIZE and chunk.text in content for chunk in chunks)
    assert all(any(sentence in chunk.text for chunk in chunks) for sentence in sentences)
    assert chunks[-1].text[:30] in chunks[-2].text
    assert chunks[0].section_label == "Intro"
    assert chunks[-1].section_label == "Triage"


def test_heading_only_chunks_are_dropped() -> None:
    chunks = split_text("## Triage\n\n" + "Check the pool. " * 100)
    assert all(chunk.text != "## Triage" for chunk in chunks)
    assert {chunk.section_label for chunk in chunks} == {"Triage"}
    # ...unless the document has nothing else to index.
    assert [chunk.text for chunk in split_text("## Triage")] == ["## Triage"]


def test_document_is_saved_with_chunks(client: FlaskClient) -> None:
    created = client.post("/api/documents", json=SQL_DOC)
    assert created.status_code == 201
    assert created.json["chunk_count"] == 1
    assert created.json["embedding_model"] == "mock-hash-v1"
    assert client.get("/api/documents").json == {"items": [created.json]}

    detail = client.get(f"/api/documents/{created.json['id']}").json
    assert detail["content"] == SQL_DOC["content"]
    assert [chunk["text"] for chunk in detail["chunks"]] == [SQL_DOC["content"]]
    assert "embedding" not in detail["chunks"][0]


def test_same_content_with_other_newlines_is_a_duplicate(client: FlaskClient) -> None:
    client.post("/api/documents", json={"title": "A", "content": "one\ntwo"})
    response = client.post("/api/documents", json={"title": "B", "content": "one\r\ntwo\r\n"})
    assert response.status_code == 409


def test_blank_content_is_rejected(client: FlaskClient) -> None:
    response = client.post("/api/documents", json={"title": "A", "content": " \n "})
    assert response.status_code == 422
    assert response.json["error"]["details"] == {"content": "Required"}


@pytest.mark.parametrize(
    ("result", "status"),
    [
        (ProviderUnavailableError("down"), 503),
        ([], 502),
        ([[1.0] * (EMBEDDING_DIM - 1)], 502),
        ([[float("nan")] * EMBEDDING_DIM], 502),
        ([[0.0] * EMBEDDING_DIM], 502),
    ],
    ids=["unavailable", "wrong-count", "wrong-dimension", "nan", "zero"],
)
def test_provider_failure_saves_nothing(
    app: Flask,
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
    result: object,
    status: int,
) -> None:
    monkeypatch.setitem(app.extensions, "embeddings", FakeProvider(result))
    assert client.post("/api/documents", json=SQL_DOC).status_code == status
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Document)) == 0
        assert db.session.scalar(select(func.count()).select_from(DocumentChunk)) == 0


def test_search_ranks_by_distance_and_returns_stored_text(app: Flask, client: FlaskClient) -> None:
    client.post("/api/documents", json=JWT_DOC)
    client.post("/api/documents", json=SQL_DOC)
    with app.app_context():
        matches = search_chunks(MockEmbeddings(), "blocking sessions")
        assert [match.title for match in matches] == ["SQL timeouts", "JWT"]
        assert matches[0].text == SQL_DOC["content"]
        assert matches[0].distance < matches[1].distance
        assert len(search_chunks(MockEmbeddings(), "blocking sessions", limit=1)) == 1


def test_models_never_mix_until_reindexed(app: Flask, client: FlaskClient) -> None:
    client.post("/api/documents", json=SQL_DOC)
    other = FakeProvider([[1.0] * EMBEDDING_DIM])
    with app.app_context():
        assert search_chunks(other, "blocking") == []
        assert reindex_documents(other) == 1
        assert reindex_documents(other) == 0
        assert len(search_chunks(other, "blocking")) == 1
