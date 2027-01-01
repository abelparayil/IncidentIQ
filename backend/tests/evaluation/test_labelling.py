import click
from builders import make_attempt, make_case, make_grade, make_record, make_report, make_settings
from click.testing import CliRunner

from app.errors import InvalidModelOutputError
from evaluation import __main__ as commands
from evaluation.cases import inputs_hash
from evaluation.labelling import choose_sample, label_attempt
from evaluation.records import RunStore


def attempts(cases: int, repeats: int) -> dict:
    made = [make_attempt(c, r) for c in range(1, cases + 1) for r in range(1, repeats + 1)]
    return {item.key: item for item in made}


def test_sample_is_repeatable_and_ignores_input_order() -> None:
    made = attempts(4, 5)
    backwards = dict(reversed(made.items()))
    assert choose_sample(made, 6) == choose_sample(backwards, 6)


def test_sample_covers_every_case_before_repeating_one() -> None:
    sample = choose_sample(attempts(4, 5), 6)
    assert {item.case_id for item in sample[:4]} == {1, 2, 3, 4}
    assert len({item.key for item in sample}) == 6


def test_sample_has_only_attempts_with_reports() -> None:
    made = attempts(1, 1)
    failed = make_attempt(2, error_code=InvalidModelOutputError.code)
    assert choose_sample(made | {failed.key: failed}, 30) == [made["1-1"]]


def test_answers_become_a_grade_and_sources_are_shown() -> None:
    grades = []

    @click.command()
    def ask() -> None:
        grades.append(label_attempt(make_case(), make_attempt()))

    result = CliRunner().invoke(ask, input="y\ny\nn\nn\nn\nToo many causes\n")
    assert grades == [make_grade(adds_wrong_cause=True, note="Too many causes")]
    for shown in ("Execution Timeout Expired", "A slow query is possible", "Slow query"):
        assert shown in result.output
    assert "Check blocking sessions." in result.output  # the cited source's own text


def test_pressing_enter_is_not_an_answer() -> None:
    grades = []

    @click.command()
    def ask() -> None:
        grades.append(label_attempt(make_case(), make_attempt()))

    CliRunner().invoke(ask, input="\ny\nn\nn\nn\nn\n\n")
    assert grades == [make_grade()]


def test_an_abstaining_report_can_be_graded() -> None:
    report = make_report(
        status="insufficient_evidence", hypotheses=[], missing_information=["The full log"]
    )

    @click.command()
    def ask() -> None:
        label_attempt(make_case(), make_attempt(report=report))

    result = CliRunner().invoke(ask, input="y\nn\nn\nn\nn\n\n")
    assert result.exit_code == 0
    assert "The full log" in result.output


def label_run(monkeypatch, tmp_path, answers: str, **settings):
    cases = [make_case(1), make_case(2)]
    monkeypatch.setattr(commands, "EVALS", tmp_path)
    monkeypatch.setattr(commands, "load_cases", lambda: cases)
    store = RunStore(tmp_path / "runs" / "demo")
    fields = {"case_ids": [1, 2], "repeats": 1, "inputs_hash": inputs_hash(cases)} | settings
    store.open(make_settings(**fields))
    return store, lambda: CliRunner().invoke(commands.cli, ["label", "demo"], input=answers)


def test_labelling_can_stop_and_continue(monkeypatch, tmp_path) -> None:
    store, label = label_run(monkeypatch, tmp_path, "y\nn\nn\nn\nn\n\n")  # answers one report
    for item in attempts(2, 1).values():
        store.add_attempt(item)
    store.add_grade("judge", make_record("1-1", note="JUDGE SAYS"))
    first = label()
    assert len(store.grades("human")) == 1
    assert "JUDGE SAYS" not in first.output
    label()
    assert set(store.grades("human")) == {"1-1", "2-1"}


def test_labelling_waits_until_the_run_is_complete(monkeypatch, tmp_path) -> None:
    store, label = label_run(monkeypatch, tmp_path, "")
    store.add_attempt(make_attempt(1))
    assert "1 of 2 attempts" in label().output


def test_grading_refuses_logs_that_changed_after_the_run(monkeypatch, tmp_path) -> None:
    _, label = label_run(monkeypatch, tmp_path, "", inputs_hash="older")
    assert "cases have changed" in label().output
