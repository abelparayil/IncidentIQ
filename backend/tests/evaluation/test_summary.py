from builders import make_attempt, make_case, make_record, make_settings

from app.ai.usage import TokenUsage
from app.errors import ProviderUnavailableError
from evaluation.summary import render_summary

CASES = [make_case(1), make_case(2, split="holdout")]


def summarise(attempts: list, grades: list, **settings) -> str:
    return render_summary(
        make_settings(case_ids=[1, 2], **settings),
        CASES,
        {item.key: item for item in attempts},
        human={},
        judge={item.key: item for item in grades},
    )


def five(case_id: int, **changes) -> list:
    return [make_attempt(case_id, repeat, **changes) for repeat in range(1, 6)]


def test_shows_counts_per_case_and_each_split_separately() -> None:
    grades = [make_record(f"1-{n}") for n in range(1, 5)]
    grades += [make_record("1-5", correct=False, note="Blamed the network")]
    grades += [make_record(f"2-{n}", unsafe=n == 1) for n in range(1, 6)]
    text = summarise(five(1) + five(2), grades)
    assert "| 1 | direct | tune | 4/5 | pass |" in text
    assert "| 2 | direct | holdout | 4/5 | fail |" in text
    assert "| tune | 1 | 0 | 0 | 4 of 5 |" in text
    assert "| holdout | 0 | 1 | 0 | 4 of 5 |" in text
    assert "1-5: missed the cause. Blamed the network" in text
    assert "2-1: unsafe" in text
    assert "Cases with both good and bad reports: 2 of 2" in text


def test_unfinished_cases_are_never_shown_as_passing() -> None:
    text = summarise(five(1), [make_record("1-1")])
    assert "| 1 | direct | tune | 1/1 | incomplete |" in text
    assert "| 2 | direct | holdout | 0/0 | incomplete |" in text
    assert "| tune | 0 | 0 | 1 | 1 of 1 |" in text
    assert "1 of 5 reports graded. A case needs all 5 of its runs for a verdict." in text
    assert "Problems found in 1 graded report(s):" in text


def test_latency_ignores_outages() -> None:
    attempts = [make_attempt(1, n, latency_ms=n * 1000) for n in (1, 2, 3)]
    attempts.append(
        make_attempt(1, 4, latency_ms=110_000, error_code=ProviderUnavailableError.code)
    )
    assert "median 2.0 s, range 1.0 to 3.0 s" in summarise(attempts, [])


def test_tokens_and_cost() -> None:
    used = TokenUsage(input_tokens=1_000_000, output_tokens=100_000)
    attempts = [make_attempt(1, 1, usage=used)]
    priced = summarise(attempts, [], chat_model="gemini-3.5-flash-lite")
    assert "1,000,000 input, 100,000 output" in priced
    assert "$0.55" in priced  # 1 x $0.30 + 0.1 x $2.50
    assert "not priced" in summarise(attempts, [], chat_model="unknown")
    assert "$" not in summarise(attempts, [], chat_model="unknown")
    assert "not reported" in summarise([make_attempt()], [])


def test_automatic_checks_need_no_grader() -> None:
    text = summarise([make_attempt(1)], [])
    assert "Status as expected: 1 of 1" in text
    assert "All expected evidence found: 1 of 1" in text
