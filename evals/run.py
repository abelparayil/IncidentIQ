"""Run the 10 evaluation cases with the configured provider and save the raw reports.

From backend/, with the database seeded:  uv run python ../evals/run.py LABEL [CASE_ID ...]

This records facts only. Whether a report is correct is judged by reading it: see RESULTS.md.
"""

import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from dotenv import load_dotenv  # noqa: E402

from app import create_app  # noqa: E402
from app.ai.prompts import PROMPT_VERSION  # noqa: E402
from app.ai.workflow import investigate  # noqa: E402
from app.errors import AppError  # noqa: E402

PAUSE_SECONDS = 5  # stay under the free tier's requests-per-minute limit


def run_case(case: dict, embeddings, chat) -> dict:
    started = time.perf_counter()
    try:
        report = investigate(case["error_log"], case["service"], embeddings, chat)
    except AppError as exc:
        cause = exc.__cause__
        result = {
            "status": "failed",
            "error_code": exc.code,
            "cause": f"{type(cause).__name__}: {str(cause)[:200]}",
        }
    else:
        # Seeded titles start with their code, for example "KB-01 — SQL timeout triage".
        codes = {item.id: item.title.split(" ")[0].rstrip(":") for item in report.evidence}
        cited = {codes[i] for item in report.hypotheses for i in item.evidence_ids}
        result = {
            "status": report.status,
            "retrieved": list(dict.fromkeys(codes.values())),
            "cited": sorted(cited),
            "report": report.model_dump(mode="json", exclude={"evidence"}),
        }
    return {"id": case["id"], "latency_ms": round((time.perf_counter() - started) * 1000)} | result


def main() -> None:
    label, wanted = sys.argv[1], {int(arg) for arg in sys.argv[2:]}
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    load_dotenv(HERE.parent / ".env")
    app = create_app()
    embeddings, chat = app.extensions["embeddings"], app.extensions["chat"]
    commit = subprocess.run(
        ["git", "describe", "--always", "--dirty"], cwd=HERE, capture_output=True, text=True
    ).stdout.strip()
    run = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit,
        "chat_model": chat.model,
        "embedding_model": embeddings.model,
        "prompt_version": PROMPT_VERSION,
        "results": [],
    }
    with app.app_context():
        for case in cases:
            if wanted and case["id"] not in wanted:
                continue
            result = run_case(case, embeddings, chat)
            run["results"].append(result)
            expected = case["expected_evidence"]
            found = [code for code in expected if code in result.get("retrieved", [])]
            cited = [code for code in expected if code in result.get("cited", [])]
            print(
                f"{case['id']:>2} {result['status']} (expected {case['expected_status']}) "
                f"found {found} cited {cited} of {expected} | all cited "
                f"{result.get('cited')} | {result['latency_ms']} ms"
            )
            time.sleep(PAUSE_SECONDS)
    path = HERE / "runs" / f"{label}.json"
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
