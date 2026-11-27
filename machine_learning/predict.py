"""Trusted local inference helpers for LibriX ML endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EVAL_DIR = Path(__file__).resolve().parent / "evaluation"


def load_eval_json(filename: str) -> dict[str, Any] | None:
    path = EVAL_DIR / filename
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
