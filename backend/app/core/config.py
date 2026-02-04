# backend/app/core/config.py
import os
from typing import List
from pydantic import BaseModel, Field


def _split_csv(value: str) -> List[str]:
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    return parts


class Settings(BaseModel):
    # ✅ ここは「必ず型注釈付き」でフィールド化する（Pydantic v2対策）
    GOOGLE_CLOUD_PROJECT: str = Field(default_factory=lambda: os.environ.get("GOOGLE_CLOUD_PROJECT", "back-front-test"))
    GOOGLE_CLOUD_LOCATION: str = Field(default_factory=lambda: os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"))

    # Data dirs
    DATA_DIR: str = Field(default_factory=lambda: os.environ.get("DATA_DIR", "./data"))
    LOGS_DIR: str = Field(default_factory=lambda: os.environ.get("LOGS_DIR", "./data/logs"))
    OUTPUTS_DIR: str = Field(default_factory=lambda: os.environ.get("OUTPUTS_DIR", "./data/outputs"))
    KB_DIR: str = Field(default_factory=lambda: os.environ.get("KB_DIR", "./data/kb"))

    # SQLite
    DB_PATH: str = Field(default_factory=lambda: os.environ.get("DB_PATH", "./data/state/task_rescue.db"))

    # CORS
    CORS_ALLOW_ORIGINS: List[str] = Field(default_factory=lambda: ["*"])

    # Business time
    BUSINESS_START: str = Field(default_factory=lambda: os.environ.get("BUSINESS_START", "09:00"))
    BUSINESS_END: str = Field(default_factory=lambda: os.environ.get("BUSINESS_END", "18:00"))

    # Stats
    EWMA_HALFLIFE_HOURS: float = Field(default_factory=lambda: float(os.environ.get("EWMA_HALFLIFE_HOURS", "48")))
    ROBUST_WINDOW: int = Field(default_factory=lambda: int(os.environ.get("ROBUST_WINDOW", "50")))
    ZSCORE_THRESHOLD: float = Field(default_factory=lambda: float(os.environ.get("ZSCORE_THRESHOLD", "2.0")))

    # RAG
    EMBEDDING_MODEL: str = Field(default_factory=lambda: os.environ.get("EMBEDDING_MODEL", "text-embedding-004"))
    RAG_TOPK: int = Field(default_factory=lambda: int(os.environ.get("RAG_TOPK", "5")))
    SELF_HEAL_CONF_THRESHOLD: float = Field(default_factory=lambda: float(os.environ.get("SELF_HEAL_CONF_THRESHOLD", "0.90")))


_raw_origins = (os.environ.get("CORS_ALLOW_ORIGINS", "*") or "").strip()
if _raw_origins in ("", "*"):
    _origins = ["*"]
else:
    _origins = _split_csv(_raw_origins)

# ✅ CORS_ALLOW_ORIGINS だけ差し替えつつ、他は default_factory で env を読む
settings = Settings(CORS_ALLOW_ORIGINS=_origins)
