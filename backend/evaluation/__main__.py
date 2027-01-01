"""Evaluation commands. From backend/:  uv run python -m evaluation --help"""

import re
from typing import get_args

import click
from dotenv import load_dotenv

from app import create_app
from app.ai.prompts import PROMPT_VERSION
from evaluation.cases import EVALS, Split, inputs_hash, load_cases
from evaluation.fingerprint import quality_fingerprint
from evaluation.records import Attempt, RunStore, Settings, SettingsChanged
from evaluation.runner import CorpusMismatch, check_corpus, run_attempts
from evaluation.summary import render_summary


def _store(context: click.Context, parameter: click.Parameter, label: str) -> RunStore:
    """Turn a run's label into its folder. Strict, because the label becomes part of a path."""
    if not re.fullmatch(r"[a-z0-9-]+", label):
        raise click.BadParameter("use only lowercase letters, digits and hyphens")
    return RunStore(EVALS / "runs" / label)


run_label = click.argument("store", metavar="LABEL", callback=_store)


@click.group()
def cli() -> None:
    """Measure the quality of investigation reports."""


@cli.command()
@run_label
@click.option("--repeats", default=5, show_default=True, type=click.IntRange(min=1))
@click.option(
    "--split", default="tune", show_default=True, type=click.Choice([*get_args(Split), "all"])
)
@click.option("--limit", type=click.IntRange(min=1), help="Stop after this many attempts.")
@click.option(
    "--pause",
    default=5,
    show_default=True,
    type=click.FloatRange(min=0),
    help="Seconds between attempts, to stay under the requests-per-minute limit.",
)
def run(store: RunStore, repeats: int, split: str, limit: int | None, pause: float) -> None:
    """Run the cases with the configured AI, or continue an unfinished run. Uses AI quota."""
    load_dotenv(EVALS.parent / ".env")
    app = create_app()
    embeddings, chat = app.extensions["embeddings"], app.extensions["chat"]
    cases = [case for case in load_cases() if split in (case.split, "all")]
    if not cases:
        raise click.ClickException(f"There are no {split} cases")
    settings = Settings(
        chat_model=chat.model,
        embedding_model=embeddings.model,
        prompt_version=PROMPT_VERSION,
        fingerprint=quality_fingerprint(),
        inputs_hash=inputs_hash(cases),
        case_ids=[case.id for case in cases],
        repeats=repeats,
    )
    with app.app_context():
        try:
            check_corpus(embeddings)
            store.open(settings)
        except (CorpusMismatch, SettingsChanged) as exc:
            raise click.ClickException(str(exc)) from exc
        result = run_attempts(
            store,
            cases,
            repeats,
            embeddings,
            chat,
            limit=limit,
            pause_seconds=pause,
            on_attempt=_show,
        )
    click.echo(f"{result.done} attempts finished, {result.remaining} remaining")
    if result.stopped_by_outage:
        click.echo("Stopped: the provider kept failing, so the quota may be used up.")
    if result.remaining:
        label = store.folder.name
        click.echo(
            f"Continue with: uv run python -m evaluation run {label} "
            f"--repeats {repeats} --split {split}"
        )


@cli.command()
@run_label
def summary(store: RunStore) -> None:
    """Print a run's scores and measurements as Markdown."""
    settings = _saved_settings(store)
    click.echo(
        render_summary(
            settings, load_cases(), store.attempts(), store.grades("human"), store.grades("judge")
        )
    )


def _saved_settings(store: RunStore) -> Settings:
    if not store.settings_file.exists():
        raise click.ClickException(f"There is no run called {store.folder.name}")
    return store.settings()


def _show(attempt: Attempt) -> None:
    outcome = attempt.report.status if attempt.report else attempt.error_code
    click.echo(f"{attempt.key:>6}  {outcome}  {attempt.latency_ms} ms")


if __name__ == "__main__":
    cli()
