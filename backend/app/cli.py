"""Developer commands, run as `flask --app app <command>`."""

import json
from pathlib import Path
from typing import TextIO

import click
from flask import Flask, current_app

from app.ai.retrieval import search_chunks
from app.ai.workflow import investigate
from app.errors import AppError, ConflictError
from app.schemas import DocumentCreate, IncidentCreate
from app.services import documents, incidents

DEMO_DATA = Path(__file__).parent.parent / "seeds" / "demo.json"


def register_commands(app: Flask) -> None:
    @app.cli.command("search")
    @click.argument("query")
    def search(query: str) -> None:
        """Show the stored chunks nearest to QUERY."""
        provider = current_app.extensions["embeddings"]
        click.echo(f"Embedding model: {provider.model}")
        try:
            matches = search_chunks(provider, query)
        except AppError as exc:
            raise click.ClickException(exc.message) from exc
        for match in matches:
            click.echo(f"\n{match.distance:.3f}  {match.title}  [chunk {match.ordinal}]")
            click.echo(match.text)

    @app.cli.command("investigate")
    @click.argument("log_file", type=click.File())
    @click.option("--service")
    def run_investigation(log_file: TextIO, service: str | None) -> None:
        """Print a report for the error log in LOG_FILE (use - for standard input)."""
        chat = current_app.extensions["chat"]
        click.echo(f"Chat model: {chat.model}", err=True)
        try:
            error_log = log_file.read().strip()[:8000]
            report = investigate(error_log, service, current_app.extensions["embeddings"], chat)
        except AppError as exc:
            raise click.ClickException(exc.message) from exc
        click.echo(report.model_dump_json(indent=2))

    @app.cli.command("seed")
    def seed() -> None:
        """Add the synthetic demo incidents and runbooks, skipping any already present."""
        data = json.loads(DEMO_DATA.read_text(encoding="utf-8"))
        provider = current_app.extensions["embeddings"]
        added = 0
        try:
            for item in data["incidents"]:
                added += _added(incidents.create_incident, IncidentCreate(**item))
            for item in data["documents"]:
                added += _added(documents.create_document, DocumentCreate(**item), provider)
        except AppError as exc:
            raise click.ClickException(f"{exc.message} ({added} added before this)") from exc
        click.echo(f"Added {added} of {len(data['incidents']) + len(data['documents'])} records")

    @app.cli.command("reindex")
    def reindex() -> None:
        """Re-embed documents indexed with a different model (run after changing AI_PROVIDER)."""
        provider = current_app.extensions["embeddings"]
        try:
            count = documents.reindex_documents(provider)
        except AppError as exc:
            raise click.ClickException(exc.message) from exc
        click.echo(f"Re-embedded {count} document(s) with {provider.model}")


def _added(create, *args) -> bool:
    try:
        create(*args)
    except ConflictError:
        return False
    return True
