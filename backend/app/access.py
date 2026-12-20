"""Optional shared access code, so a hosted demo is not open to everyone with the address.

This protects the demo's quota and data from strangers. It is not user authentication.
"""

import hmac

from flask import Flask, request

from app.errors import AccessDeniedError

HEADER = "X-Access-Code"


def require_access_code(app: Flask) -> None:
    @app.before_request
    def check() -> None:
        code = app.config.get("DEMO_ACCESS_CODE")
        is_protected = request.path.startswith("/api/") and request.path != "/api/health"
        if not code or not is_protected:
            return
        sent = request.headers.get(HEADER, "")
        # compare_digest takes the same time wherever the first wrong character is.
        if not hmac.compare_digest(sent.encode(), code.encode()):
            raise AccessDeniedError("This demo is private. Open the full link you were given.")
