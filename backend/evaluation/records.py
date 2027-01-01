"""What a run saves, and where: one folder per run, with a line added as each result arrives."""

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.ai.report import Report
from app.ai.usage import TokenUsage
from app.errors import ProviderUnavailableError
from evaluation.grading import Grade

Grader = Literal["human", "judge"]


class SettingsChanged(Exception):
    """Continuing this run would mix results that cannot be compared."""


class Settings(BaseModel):
    """Everything that must stay the same from a run's first attempt to its last."""

    chat_model: str
    embedding_model: str
    prompt_version: str
    fingerprint: str
    inputs_hash: str
    case_ids: list[int]
    repeats: int


class Attempt(BaseModel):
    """One case, run once. Has either a report or an error code."""

    case_id: int
    repeat: int
    finished_at: datetime
    latency_ms: int
    usage: TokenUsage | None
    report: Report | None
    error_code: str | None = None
    cause: str | None = None

    @property
    def key(self) -> str:
        return f"{self.case_id}-{self.repeat}"

    @property
    def is_outage(self) -> bool:
        """The provider was down, which says nothing about report quality."""
        return self.error_code == ProviderUnavailableError.code


class GradeRecord(BaseModel):
    key: str  # the attempt's key
    grader: str
    grade: Grade


class RunStore:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.settings_file = folder / "run.json"
        self.attempts_file = folder / "attempts.jsonl"

    def open(self, settings: Settings) -> None:
        """Start a run, or continue one that used exactly these settings."""
        if self.settings_file.exists():
            saved, wanted = self.settings().model_dump(), settings.model_dump()
            if changed := [name for name in wanted if saved[name] != wanted[name]]:
                raise SettingsChanged(f"Changed since this run started: {', '.join(changed)}")
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        self.settings_file.write_text(settings.model_dump_json(indent=2) + "\n", encoding="utf-8")

    def settings(self) -> Settings:
        return Settings.model_validate_json(self.settings_file.read_bytes())

    def attempts(self) -> dict[str, Attempt]:
        """Newest attempt per key, so a retried outage replaces the failure."""
        lines = _complete_lines(self.attempts_file)
        return {item.key: item for item in map(Attempt.model_validate_json, lines)}

    def add_attempt(self, attempt: Attempt) -> None:
        _append(self.attempts_file, attempt)

    def grades(self, who: Grader) -> dict[str, GradeRecord]:
        lines = _complete_lines(self._grades_file(who))
        return {item.key: item for item in map(GradeRecord.model_validate_json, lines)}

    def add_grade(self, who: Grader, record: GradeRecord) -> None:
        _append(self._grades_file(who), record)

    def _grades_file(self, who: Grader) -> Path:
        return self.folder / f"{who}.jsonl"


def _complete_lines(path: Path) -> list[bytes]:
    """Ignore an unfinished last line, left behind if the process was killed while writing."""
    content = path.read_bytes() if path.exists() else b""
    return content.split(b"\n")[:-1]


def _append(path: Path, record: BaseModel) -> None:
    complete = sum(len(line) + 1 for line in _complete_lines(path))
    with path.open("ab") as file:
        file.truncate(complete)
        file.write(record.model_dump_json().encode() + b"\n")
