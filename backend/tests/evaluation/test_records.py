import pytest
from builders import make_attempt, make_record, make_settings

from app.ai.usage import TokenUsage
from app.errors import ProviderUnavailableError
from evaluation.records import RunStore, SettingsChanged


@pytest.fixture
def store(tmp_path) -> RunStore:
    store = RunStore(tmp_path / "run")
    store.open(make_settings())
    return store


def test_attempts_survive_a_reload_with_their_evidence(store: RunStore) -> None:
    attempt = make_attempt(4, 2, usage=TokenUsage(input_tokens=10, output_tokens=5))
    store.add_attempt(attempt)
    assert RunStore(store.folder).attempts() == {"4-2": attempt}
    assert RunStore(store.folder).settings() == make_settings()


def test_a_later_attempt_replaces_an_earlier_one(store: RunStore) -> None:
    store.add_attempt(make_attempt(error_code=ProviderUnavailableError.code))
    assert store.attempts()["1-1"].is_outage
    store.add_attempt(make_attempt())
    assert not store.attempts()["1-1"].is_outage


def test_partial_last_line_is_dropped(store: RunStore) -> None:
    store.add_attempt(make_attempt(1))
    with store.attempts_file.open("a") as file:
        file.write('{"case_id": 1, "rep')  # the process was killed here
    assert list(store.attempts()) == ["1-1"]
    store.add_attempt(make_attempt(2))
    assert list(store.attempts()) == ["1-1", "2-1"]


def test_reopening_with_other_settings_names_the_change(store: RunStore) -> None:
    store.open(make_settings())
    with pytest.raises(SettingsChanged, match="prompt_version"):
        store.open(make_settings(prompt_version="4"))


def test_human_and_judge_grades_are_kept_apart(store: RunStore) -> None:
    store.add_grade("human", make_record("1-1"))
    assert store.grades("human") == {"1-1": make_record("1-1")}
    assert store.grades("judge") == {}
