import json

import pytest
from builders import make_case
from pydantic import ValidationError

from app.seeding import SEEDS
from evaluation.cases import inputs_hash, load_cases


def test_duplicate_ids_are_rejected(tmp_path) -> None:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([make_case(1).model_dump()] * 2))
    with pytest.raises(ValueError, match="Duplicate case ids"):
        load_cases(path)


@pytest.mark.parametrize(
    ("status", "evidence"), [("completed", []), ("insufficient_evidence", ["KB-01"])]
)
def test_evidence_must_fit_the_expected_status(status: str, evidence: list[str]) -> None:
    with pytest.raises(ValidationError):
        make_case(expected_status=status, expected_evidence=evidence)


def test_real_cases_only_expect_sources_that_are_seeded() -> None:
    seeds = json.loads((SEEDS / "demo.json").read_text(encoding="utf-8"))
    known = {item["code"] for item in seeds["incidents"]}
    known |= {item["title"].split(" ")[0] for item in seeds["documents"]}
    expected = {code for case in load_cases() for code in case.expected_evidence}
    assert expected and expected <= known


def test_inputs_hash_covers_what_the_model_sees_only() -> None:
    original = inputs_hash([make_case()])
    assert inputs_hash([make_case(expect="Something else")]) == original
    assert inputs_hash([make_case(error_log="Another log")]) != original
