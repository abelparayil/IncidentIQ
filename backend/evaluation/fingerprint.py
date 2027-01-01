"""Identifies the code and data that decide report quality, to tell when results are out of date."""

import ast
import hashlib
import json
from pathlib import Path

from app.seeding import SEEDS

AI_CODE = Path(__file__).resolve().parents[1] / "app" / "ai"


def quality_fingerprint() -> str:
    return hash_sources([*sorted(AI_CODE.glob("*.py")), SEEDS / "demo.json"])


def hash_sources(files: list[Path]) -> str:
    """Hash parsed content, so comments and formatting do not make old results look stale."""
    digest = hashlib.sha256()
    for file in files:
        text = file.read_text(encoding="utf-8")
        parsed = ast.dump(ast.parse(text)) if file.suffix == ".py" else json.dumps(json.loads(text))
        digest.update(f"{file.name}\n{parsed}\n".encode())
    return digest.hexdigest()
