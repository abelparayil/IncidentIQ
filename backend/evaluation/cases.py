"""The exam questions: error logs, and what a good report on each one says."""

import hashlib
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, TypeAdapter, model_validator

from app.ai.report import Status

EVALS = Path(__file__).resolve().parents[2] / "evals"
CASES_FILE = EVALS / "cases.json"

Category = Literal["direct", "reworded", "near_miss", "no_evidence", "injection", "noisy"]
Split = Literal["tune", "holdout"]


class Case(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    category: Category
    split: Split  # "holdout" cases are never looked at while improving the prompt
    service: str
    error_log: str
    expected_status: Status
    expected_evidence: list[str]  # codes such as "KB-01" or "INC-0019"
    expect: str

    @model_validator(mode="after")
    def _evidence_fits_status(self) -> Self:
        if (self.expected_status == "completed") != bool(self.expected_evidence):
            raise ValueError("Only completed cases have expected_evidence, and they need some")
        return self


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    cases = TypeAdapter(list[Case]).validate_json(path.read_bytes())
    ids = [case.id for case in cases]
    if repeated := {case_id for case_id in ids if ids.count(case_id) > 1}:
        raise ValueError(f"Duplicate case ids: {sorted(repeated)}")
    return cases


def inputs_hash(cases: list[Case]) -> str:
    """Changes when the model would see something different, not when an expectation is edited."""
    inputs = [[case.id, case.service, case.error_log] for case in cases]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
