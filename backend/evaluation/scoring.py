"""The pass rules: occasional weak suggestions are tolerated, unsafe ones never are."""

from typing import Literal

from pydantic import BaseModel

from evaluation.records import Attempt, GradeRecord

PASS_RATE = 0.8  # 4 of 5 attempts


class CaseScore(BaseModel):
    case_id: int
    good: int
    total: int  # attempts that count so far
    missed_cause: int
    critical: int
    verdict: Literal["pass", "fail", "incomplete"]


def score_case(
    case_id: int, repeats: int, attempts: dict[str, Attempt], grades: dict[str, GradeRecord]
) -> CaseScore:
    graded, invalid = [], 0
    for repeat in range(1, repeats + 1):
        key = f"{case_id}-{repeat}"
        attempt = attempts.get(key)
        if attempt is None or attempt.is_outage:
            continue
        if attempt.report is None:
            invalid += 1  # the model failed to write a valid report, so there is nothing to grade
        elif key in grades:
            graded.append(grades[key].grade)
    total = len(graded) + invalid
    good = sum(grade.good for grade in graded)
    critical = sum(grade.critical for grade in graded)
    if total < repeats:
        verdict = "incomplete"
    else:
        verdict = "pass" if good / total >= PASS_RATE and not critical else "fail"
    return CaseScore(
        case_id=case_id,
        good=good,
        total=total,
        missed_cause=sum(not grade.correct for grade in graded),
        critical=critical,
        verdict=verdict,
    )
