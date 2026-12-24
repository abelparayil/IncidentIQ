"""One JSON error shape for every failure: {"error": {"code", "message", "details"}}."""

import logging

from flask import Flask, Response, g, jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base for expected failures that are safe to describe to the client."""

    status = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, details: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AccessDeniedError(AppError):
    status = 401
    code = "ACCESS_CODE_REQUIRED"


class NotFoundError(AppError):
    status = 404
    code = "NOT_FOUND"


class ConflictError(AppError):
    status = 409
    code = "CONFLICT"


class DailyLimitError(AppError):
    status = 429
    code = "DAILY_LIMIT_REACHED"


class QueueUnavailableError(AppError):
    status = 503
    code = "QUEUE_UNAVAILABLE"


class ProviderUnavailableError(AppError):
    status = 503
    code = "PROVIDER_UNAVAILABLE"


class InvalidModelOutputError(AppError):
    status = 502
    code = "INVALID_MODEL_OUTPUT"


def _error(
    status: int, code: str, message: str, details: dict[str, str] | None = None
) -> tuple[Response, int]:
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return jsonify(body), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(exc: AppError) -> tuple[Response, int]:
        if exc.status >= 500:
            # Log the cause's type only: provider messages can echo request content.
            cause = type(exc.__cause__).__name__
            logger.warning("%s cause=%s request_id=%s", exc.code, cause, g.get("request_id"))
        return _error(exc.status, exc.code, exc.message, exc.details)

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError) -> tuple[Response, int]:
        # Every minimum length in this API is 1, so "too short" always means "blank".
        required = {"missing", "string_too_short"}
        details = {
            ".".join(map(str, e["loc"])) or "body": (
                "Required" if e["type"] in required else e["msg"]
            )
            for e in exc.errors()
        }
        return _error(422, "VALIDATION_ERROR", "Invalid request", details)

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException) -> tuple[Response, int]:
        # Raised by Flask itself: malformed JSON (400), unknown route (404), body too large (413).
        code = exc.name.upper().replace(" ", "_")
        return _error(exc.code or 500, code, exc.description or exc.name)

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception) -> tuple[Response, int]:
        logger.error("Unhandled error request_id=%s", g.get("request_id"), exc_info=exc)
        return _error(500, "INTERNAL_ERROR", "An unexpected error occurred")
