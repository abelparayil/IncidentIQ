"""Tests run against real PostgreSQL, with the schema built by the real migrations."""

import os
from collections.abc import Callable

import pytest
from fakeredis import FakeStrictRedis
from flask import Flask
from flask.testing import FlaskClient
from flask_migrate import upgrade
from rq import Queue, SimpleWorker
from sqlalchemy import delete, make_url

from app import create_app
from app.ai.chat import MockChat
from app.ai.provider import MockEmbeddings
from app.extensions import db
from app.jobs import QUEUE_NAME
from app.models import Document, Incident, Investigation


@pytest.fixture(scope="session")
def app() -> Flask:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.exit("TEST_DATABASE_URL is not set", returncode=2)
    # Tests delete rows, so refuse to run against anything that is not clearly a test DB.
    if not (make_url(url).database or "").endswith("_test"):
        pytest.exit("TEST_DATABASE_URL must name a database ending in _test", returncode=2)
    app = create_app(
        {"SQLALCHEMY_DATABASE_URI": url, "TESTING": True},
        ai=(MockEmbeddings(), MockChat()),
        queue=Queue(QUEUE_NAME, connection=FakeStrictRedis()),  # in memory, no server needed
    )
    with app.app_context():
        upgrade()
    return app


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    with app.app_context():
        db.session.execute(delete(Incident))
        db.session.execute(delete(Investigation))
        db.session.execute(delete(Document))  # chunks go too (ON DELETE CASCADE)
        db.session.commit()
    app.extensions["queue"].empty()
    return app.test_client()


@pytest.fixture
def work(app: Flask) -> Callable[[], None]:
    """Run everything waiting on the queue, as the worker process would."""

    def run_queued_jobs() -> None:
        queue = app.extensions["queue"]
        with app.app_context():
            SimpleWorker([queue], connection=queue.connection).work(burst=True)

    return run_queued_jobs
