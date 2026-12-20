"""Serve the built React app, when there is one. In development Vite does this instead."""

from pathlib import Path

from flask import Flask, Response, abort, send_from_directory
from werkzeug.exceptions import NotFound

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def register_web(app: Flask, web_dir: Path = WEB_DIR) -> None:
    if not (web_dir / "index.html").is_file():
        return

    @app.get("/", defaults={"path": "index.html"})
    @app.get("/<path:path>")
    def web(path: str) -> Response:
        if path.startswith("api/"):
            abort(404)
        try:
            return send_from_directory(web_dir, path)
        except NotFound:
            # React Router owns paths such as /history/<id>.
            return send_from_directory(web_dir, "index.html")
