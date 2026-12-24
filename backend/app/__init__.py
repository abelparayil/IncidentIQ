"""Application factory: the composition root, roughly Program.cs."""

import uuid

from flask import Flask, Response, g
from rq import Queue

from app import models  # noqa: F401  (registers tables so migrations can see them)
from app.access import require_access_code
from app.ai.chat import ChatProvider
from app.ai.provider import EmbeddingProvider
from app.api import documents, health, incidents, investigations
from app.cli import register_commands
from app.config import load_ai_providers, load_config
from app.errors import register_error_handlers
from app.extensions import db, migrate
from app.jobs import make_queue
from app.web import register_web


def create_app(
    config: dict[str, object] | None = None,
    ai: tuple[EmbeddingProvider, ChatProvider] | None = None,
    queue: Queue | None = None,
) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.update(
        MAX_CONTENT_LENGTH=256 * 1024,
        # hide_parameters keeps row contents out of SQL error logs.
        SQLALCHEMY_ENGINE_OPTIONS={"hide_parameters": True, "pool_pre_ping": True},
    )
    app.config.update(config if config is not None else load_config())

    # Explicit dependency injection: tests pass a fake, normal startup builds one from settings.
    app.extensions["embeddings"], app.extensions["chat"] = ai or load_ai_providers()
    app.extensions["queue"] = queue if queue is not None else make_queue(app.config["REDIS_URL"])
    db.init_app(app)
    migrate.init_app(app, db)
    register_error_handlers(app)
    register_commands(app)
    app.register_blueprint(health.bp)
    app.register_blueprint(incidents.bp)
    app.register_blueprint(documents.bp)
    app.register_blueprint(investigations.bp)

    @app.before_request
    def assign_request_id() -> None:
        g.request_id = str(uuid.uuid4())

    require_access_code(app)  # after the request id, so a refusal carries one too
    register_web(app)

    @app.after_request
    def add_request_id(response: Response) -> Response:
        response.headers["X-Request-ID"] = g.get("request_id", "")
        return response

    return app
