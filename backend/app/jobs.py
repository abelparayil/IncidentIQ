"""The job queue: the API adds investigation ids, and the worker process runs them."""

import uuid

from flask import current_app
from redis import Redis
from rq import Queue

from app.extensions import db
from app.services import investigations as service

QUEUE_NAME = "investigations"


def make_queue(redis_url: str) -> Queue:
    # Connecting happens on first use, so the app can be built while Redis is down.
    return Queue(QUEUE_NAME, connection=Redis.from_url(redis_url, socket_connect_timeout=2))


def run_investigation(investigation_id: str) -> None:
    """The job. Needs an app context, which the worker process provides."""
    ai = current_app.extensions
    try:
        service.run(uuid.UUID(investigation_id), ai["embeddings"], ai["chat"])
    finally:
        db.session.remove()  # one worker runs many jobs; do not carry state between them
