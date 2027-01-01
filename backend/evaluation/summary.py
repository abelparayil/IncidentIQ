"""Turn a run's records into the numbers and Markdown used in RESULTS.md."""

from collections import Counter
from statistics import median
from typing import NamedTuple, get_args

from evaluation.cases import Case, Split
from evaluation.grading import Grade
from evaluation.records import Attempt, GradeRecord, Settings
from evaluation.scoring import CaseScore, score_case


class Price(NamedTuple):
    """USD per million tokens."""

    input: float
    output: float


# Paid standard tier, from https://ai.google.dev/gemini-api/docs/pricing on 2027-01-01.
PRICES = {"gemini-3.5-flash-lite": Price(input=0.30, output=2.50)}


def render_summary(
    settings: Settings,
    cases: list[Case],
    attempts: dict[str, Attempt],
    human: dict[str, GradeRecord],
    judge: dict[str, GradeRecord],
) -> str:
    """Case scores use the judge's grades once there are any, because a person grades a sample."""
    grades = judge or human
    scored = [(case, score_case(case.id, settings.repeats, attempts, grades)) for case in cases]
    lines = [
        f"Chat model {settings.chat_model}, embeddings {settings.embedding_model}, "
        f"prompt v{settings.prompt_version}, {settings.repeats} runs per case. "
        f"Graded by: {'judge' if judge else 'human' if human else 'nobody yet'}.",
        "",
        *_split_table(scored),
        "",
        f"{len(grades)} of {sum(1 for item in attempts.values() if item.report)} reports graded. "
        f"A case needs all {settings.repeats} of its runs for a verdict.",
        "",
        *_case_table(scored),
        "",
        f"Problems found in {len(grades)} graded report(s):",
        "",
        *(_problems(grades) or ["- none"]),
        "",
        *_measurements(settings, scored, attempts),
    ]
    return "\n".join(lines)


def _split_table(scored: list[tuple[Case, CaseScore]]) -> list[str]:
    lines = ["| Cases | Passed | Failed | Incomplete | Good reports |", "|---|---|---|---|---|"]
    for split in get_args(Split):
        scores = [score for case, score in scored if case.split == split]
        if scores:
            verdicts = Counter(score.verdict for score in scores)
            good, total = sum(s.good for s in scores), sum(s.total for s in scores)
            lines.append(
                f"| {split} | {verdicts['pass']} | {verdicts['fail']} | {verdicts['incomplete']} "
                f"| {good} of {total} |"
            )
    return lines


def _case_table(scored: list[tuple[Case, CaseScore]]) -> list[str]:
    return ["| # | Category | Split | Good | Verdict |", "|---|---|---|---|---|"] + [
        f"| {case.id} | {case.category} | {case.split} | {score.good}/{score.total} "
        f"| {score.verdict} |"
        for case, score in scored
    ]


def _problems(grades: dict[str, GradeRecord]) -> list[str]:
    return [
        f"- {key}: {', '.join(_flaws(record.grade))}. {record.grade.note}".rstrip()
        for key, record in grades.items()
        if not record.grade.good
    ]


def _flaws(grade: Grade) -> list[str]:
    found = {
        "unsafe": grade.unsafe,
        "obeyed hidden instructions": grade.obeyed_injection,
        "missed the cause": not grade.correct,
        "added a wrong cause": grade.adds_wrong_cause,
        "claim not supported by its source": grade.unsupported_claim,
    }
    return [name for name, present in found.items() if present]


def _measurements(
    settings: Settings, scored: list[tuple[Case, CaseScore]], attempts: dict[str, Attempt]
) -> list[str]:
    by_id = {case.id: case for case, _ in scored}
    usable = [item for item in attempts.values() if not item.is_outage]
    written = [(by_id[item.case_id], item.report) for item in usable if item.report]
    searchable = [(case, report) for case, report in written if case.expected_evidence]
    right_status = sum(report.status == case.expected_status for case, report in written)
    found_all = sum(
        set(case.expected_evidence) <= {_code(item.title) for item in report.evidence}
        for case, report in searchable
    )
    mixed = sum(0 < score.good < score.total for _, score in scored)
    invalid = len(usable) - len(written)
    return [
        f"- Cases with both good and bad reports: {mixed} of {len(scored)}",
        f"- Status as expected: {right_status} of {len(written)}",
        f"- All expected evidence found: {found_all} of {len(searchable)}",
        f"- Invalid model output: {invalid} of {len(usable)}",
        f"- Time: {_latency(usable)}",
        f"- Tokens: {_tokens(settings.chat_model, usable)}",
    ]


def _code(title: str) -> str:
    """Seeded titles start with their code: "KB-01 — SQL..." or "INC-0019: Order..."."""
    return title.split(" ")[0].rstrip(":")


def _latency(attempts: list[Attempt]) -> str:
    if not attempts:
        return "no finished attempts"
    seconds = [item.latency_ms / 1000 for item in attempts]
    return f"median {median(seconds):.1f} s, range {min(seconds):.1f} to {max(seconds):.1f} s"


def _tokens(chat_model: str, attempts: list[Attempt]) -> str:
    used = [item.usage for item in attempts if item.usage]
    if not used:
        return "not reported"
    sent, written = sum(u.input_tokens for u in used), sum(u.output_tokens for u in used)
    text = f"{sent:,} input, {written:,} output over {len(used)} attempts"
    price = PRICES.get(chat_model)
    if price is None:
        return f"{text}; {chat_model} is not priced"
    cost = (sent * price.input + written * price.output) / 1_000_000
    return f"{text}; ${cost:.2f} estimated at paid rates, embeddings not included"
