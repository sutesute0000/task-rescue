from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from app.core.config import settings


def _connect() -> sqlite3.Connection:
    Path(settings.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def get_conn() -> sqlite3.Connection:
    return _connect()


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    # ingestions: which log files are processed
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ingestions (
          log_file TEXT PRIMARY KEY,
          ingested_at TEXT NOT NULL,
          log_timestamp TEXT
        );
        """
    )

    # topics: fixed canonical topic list
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS topics (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT UNIQUE NOT NULL,
          created_at TEXT NOT NULL
        );
        """
    )

    # threads/messages
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS threads (
          thread_id TEXT PRIMARY KEY,
          created_at TEXT,
          topic TEXT,
          channel TEXT,
          last_message_at TEXT,
          last_ball_owner TEXT
        );
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
          msg_id TEXT PRIMARY KEY,
          thread_id TEXT NOT NULL,
          ts TEXT NOT NULL,
          user_id TEXT NOT NULL,
          text TEXT NOT NULL,
          mentions_json TEXT,
          intent TEXT,
          FOREIGN KEY(thread_id) REFERENCES threads(thread_id)
        );
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(thread_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_user_ts ON messages(user_id, ts);")

    # edges: mention edges per topic
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS edges (
          topic TEXT NOT NULL,
          src TEXT NOT NULL,
          dst TEXT NOT NULL,
          weight INTEGER NOT NULL,
          PRIMARY KEY(topic, src, dst)
        );
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_edges_topic ON edges(topic);")

    # pagerank scores topic x user
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS pagerank (
          topic TEXT NOT NULL,
          user_id TEXT NOT NULL,
          score REAL NOT NULL,
          updated_at TEXT NOT NULL,
          PRIMARY KEY(topic, user_id)
        );
        """
    )

    # holding events and samples for stats
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS holding_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          thread_id TEXT NOT NULL,
          owner_user_id TEXT NOT NULL,
          start_ts TEXT NOT NULL,
          end_ts TEXT NOT NULL,
          minutes INTEGER NOT NULL,
          created_at TEXT NOT NULL
        );
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_holding_owner ON holding_events(owner_user_id);")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS user_stats (
          user_id TEXT PRIMARY KEY,
          ewma_mu REAL NOT NULL,
          median REAL NOT NULL,
          mad REAL NOT NULL,
          sigma_robust REAL NOT NULL,
          sample_count INTEGER NOT NULL,
          updated_at TEXT NOT NULL
        );
        """
    )

    # alerts / wip
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS alerts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id TEXT NOT NULL,
          thread_id TEXT NOT NULL,
          zscore REAL NOT NULL,
          created_at TEXT NOT NULL
        );
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alerts_user ON alerts(user_id);")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS wip (
          user_id TEXT PRIMARY KEY,
          wip_count INTEGER NOT NULL,
          updated_at TEXT NOT NULL
        );
        """
    )

    # RAG chunks and embeddings (stored as JSON array for demo)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS rag_chunks (
          chunk_id TEXT PRIMARY KEY,
          thread_id TEXT NOT NULL,
          kind TEXT NOT NULL, -- 'child' or 'parent'
          content TEXT NOT NULL
        );
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rag_thread ON rag_chunks(thread_id);")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS embeddings (
          chunk_id TEXT PRIMARY KEY,
          vector_json TEXT NOT NULL
        );
        """
    )

    conn.commit()
    conn.close()


def json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def json_loads(s: Optional[str]) -> Any:
    if not s:
        return None
    return json.loads(s)
