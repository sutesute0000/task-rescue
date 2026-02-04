# backend/app/services/logs/loader.py

from pathlib import Path
from app.core.config import settings
from app.utils.io import read_json


def list_log_files() -> list[str]:
    logs_dir = Path(settings.LOGS_DIR)
    if not logs_dir.exists():
        return []
    files = [p.name for p in logs_dir.glob("*.json") if p.is_file()]
    files.sort()
    return files


def load_log_json(log_file: str) -> dict:
    # ✅ 最低限のファイル名チェック（ディレクトリ区切りは禁止）
    if "/" in log_file or "\\" in log_file or ".." in log_file:
        raise FileNotFoundError(f"Invalid log_file: {log_file}")

    logs_dir = Path(settings.LOGS_DIR)
    path = logs_dir / log_file
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Log file not found: {log_file}")
    return read_json(path)
