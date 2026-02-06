from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# backend/ を基準に data/logs を見る
BASE_DIR = Path(__file__).resolve().parents[3]  # .../backend
LOG_DIR = BASE_DIR / "data" / "logs"


def list_log_files() -> list[str]:
    if not LOG_DIR.exists():
        return []
    return sorted([p.name for p in LOG_DIR.glob("*.json")])


def load_log_json(log_file: str) -> dict[str, Any]:
    path = LOG_DIR / log_file
    if not path.exists():
        raise FileNotFoundError(f"log file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)