from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.services.state.db import get_conn, json_dumps, json_loads
from app.utils.time import now_iso


# ---------- ingestion ----------
def list_processed() -> set[str]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT log_file FROM ingestions;")
    rows = cur.fetchall()
    conn.close()
    return {r["log_file"] for r in rows}


def mark_ingested(log_file: str, log_timestamp: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO ingestions(log_file, ingested_at, log_timestamp) VALUES(?,?,?)",
        (log_file, now_iso(), log_timestamp or None),
    )
    conn.commit()
    conn.close()


# ---------- topics ----------
def get_topics() -> list[str]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT name FROM topics ORDER BY name ASC;")
    rows = cur.fetchall()
    conn.close()
    return [r["name"] for r in rows]


def ensure_topic(name: str) -> bool:
    """
    returns True if inserted new
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO topics(name, created_at) VALUES(?,?)", (name, now_iso()))
        conn.commit()
        conn.close()
        return True
    except Exception:
        conn.close()
        return False


# ---------- threads/messages ----------
def upsert_thread(thread_id: str, created_at: str, topic: str, channel: str, last_message_at: str, last_ball_owner: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO threads(thread_id, created_at, topic, channel, last_message_at, last_ball_owner)
        VALUES(?,?,?,?,?,?)
        ON CONFLICT(thread_id) DO UPDATE SET
          created_at=excluded.created_at,
          topic=excluded.topic,
          channel=excluded.channel,
          last_message_at=excluded.last_message_at,
          last_ball_owner=excluded.last_ball_owner
        """,
        (thread_id, created_at, topic, channel, last_message_at, last_ball_owner),
    )
    conn.commit()
    conn.close()


def upsert_message(msg_id: str, thread_id: str, ts: str, user_id: str, text: str, mentions: list[str], intent: Optional[str]) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO messages(msg_id, thread_id, ts, user_id, text, mentions_json, intent)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(msg_id) DO UPDATE SET
          ts=excluded.ts,
          user_id=excluded.user_id,
          text=excluded.text,
          mentions_json=excluded.mentions_json,
          intent=excluded.intent
        """,
        (msg_id, thread_id, ts, user_id, text, json_dumps(mentions), intent),
    )
    conn.commit()
    conn.close()


def get_thread_messages(thread_id: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT msg_id, ts, user_id, text, mentions_json, intent FROM messages WHERE thread_id=? ORDER BY ts ASC", (thread_id,))
    rows = cur.fetchall()
    conn.close()
    out = []
    for r in rows:
        out.append(
            {
                "msg_id": r["msg_id"],
                "ts": r["ts"],
                "user_id": r["user_id"],
                "text": r["text"],
                "mentions": json_loads(r["mentions_json"]) or [],
                "intent": r["intent"],
            }
        )
    return out


def get_thread(topic_thread_id: str) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM threads WHERE thread_id=?", (topic_thread_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ---------- edges/pagerank ----------
def add_edge(topic: str, src: str, dst: str, w: int = 1) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT weight FROM edges WHERE topic=? AND src=? AND dst=?", (topic, src, dst))
    row = cur.fetchone()
    if row:
        nw = int(row["weight"]) + w
        cur.execute("UPDATE edges SET weight=? WHERE topic=? AND src=? AND dst=?", (nw, topic, src, dst))
        conn.commit()
        conn.close()
        return w
    cur.execute("INSERT INTO edges(topic, src, dst, weight) VALUES(?,?,?,?)", (topic, src, dst, w))
    conn.commit()
    conn.close()
    return w


def get_edges_for_topic(topic: str) -> dict[tuple[str, str], int]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT src, dst, weight FROM edges WHERE topic=?", (topic,))
    rows = cur.fetchall()
    conn.close()
    m: dict[tuple[str, str], int] = {}
    for r in rows:
        m[(r["src"], r["dst"])] = int(r["weight"])
    return m


def upsert_pagerank(topic: str, scores: dict[str, float]) -> None:
    conn = get_conn()
    cur = conn.cursor()
    ts = now_iso()
    for user_id, score in scores.items():
        cur.execute(
            """
            INSERT INTO pagerank(topic, user_id, score, updated_at)
            VALUES(?,?,?,?)
            ON CONFLICT(topic, user_id) DO UPDATE SET score=excluded.score, updated_at=excluded.updated_at
            """,
            (topic, user_id, float(score), ts),
        )
    conn.commit()
    conn.close()


def get_pagerank(topic: str) -> dict[str, float]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT user_id, score FROM pagerank WHERE topic=?", (topic,))
    rows = cur.fetchall()
    conn.close()
    return {r["user_id"]: float(r["score"]) for r in rows}


# ---------- holding / stats ----------
def add_holding_event(thread_id: str, owner_user_id: str, start_ts: str, end_ts: str, minutes: int) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO holding_events(thread_id, owner_user_id, start_ts, end_ts, minutes, created_at) VALUES(?,?,?,?,?,?)",
        (thread_id, owner_user_id, start_ts, end_ts, int(minutes), now_iso()),
    )
    conn.commit()
    conn.close()


def list_recent_holding_minutes(user_id: str, limit: int) -> list[int]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT minutes FROM holding_events WHERE owner_user_id=? ORDER BY id DESC LIMIT ?",
        (user_id, int(limit)),
    )
    rows = cur.fetchall()
    conn.close()
    return [int(r["minutes"]) for r in rows]


def upsert_user_stats(user_id: str, ewma_mu: float, median: float, mad: float, sigma_robust: float, sample_count: int) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO user_stats(user_id, ewma_mu, median, mad, sigma_robust, sample_count, updated_at)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET
          ewma_mu=excluded.ewma_mu,
          median=excluded.median,
          mad=excluded.mad,
          sigma_robust=excluded.sigma_robust,
          sample_count=excluded.sample_count,
          updated_at=excluded.updated_at
        """,
        (user_id, float(ewma_mu), float(median), float(mad), float(sigma_robust), int(sample_count), now_iso()),
    )
    conn.commit()
    conn.close()


def get_user_stats(user_id: str) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user_stats WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def list_user_stats() -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user_stats;")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- alerts / wip ----------
def add_alert(user_id: str, thread_id: str, zscore: float) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO alerts(user_id, thread_id, zscore, created_at) VALUES(?,?,?,?)", (user_id, thread_id, float(zscore), now_iso()))
    conn.commit()
    conn.close()


def get_recent_alert_users(hours: int = 24) -> set[str]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT DISTINCT user_id FROM alerts
        WHERE datetime(created_at) >= datetime('now', ?)
        """,
        (f"-{int(hours)} hours",),
    )
    rows = cur.fetchall()
    conn.close()
    return {r["user_id"] for r in rows}


def get_wip(user_id: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT wip_count FROM wip WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return int(row["wip_count"]) if row else 0


def set_wip(user_id: str, wip_count: int) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO wip(user_id, wip_count, updated_at) VALUES(?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET wip_count=excluded.wip_count, updated_at=excluded.updated_at
        """,
        (user_id, int(wip_count), now_iso()),
    )
    conn.commit()
    conn.close()


# ---------- RAG ----------
def upsert_chunk(chunk_id: str, thread_id: str, kind: str, content: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO rag_chunks(chunk_id, thread_id, kind, content)
        VALUES(?,?,?,?)
        ON CONFLICT(chunk_id) DO UPDATE SET content=excluded.content
        """,
        (chunk_id, thread_id, kind, content),
    )
    conn.commit()
    conn.close()


def upsert_embedding(chunk_id: str, vector: list[float]) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO embeddings(chunk_id, vector_json)
        VALUES(?,?)
        ON CONFLICT(chunk_id) DO UPDATE SET vector_json=excluded.vector_json
        """,
        (chunk_id, json_dumps(vector)),
    )
    conn.commit()
    conn.close()


def get_all_embeddings() -> dict[str, list[float]]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT chunk_id, vector_json FROM embeddings;")
    rows = cur.fetchall()
    conn.close()
    out = {}
    for r in rows:
        out[r["chunk_id"]] = json_loads(r["vector_json"]) or []
    return out


def get_chunk(chunk_id: str) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT chunk_id, thread_id, kind, content FROM rag_chunks WHERE chunk_id=?", (chunk_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_parent_chunk(thread_id: str) -> Optional[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT chunk_id, thread_id, kind, content FROM rag_chunks WHERE thread_id=? AND kind='parent' LIMIT 1", (thread_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_messages_in_range(user_id: str, start_iso: str) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT ts, thread_id, user_id, text FROM messages WHERE ts >= ? AND (user_id=? OR text LIKE ?) ORDER BY ts ASC",
        (start_iso, user_id, f"%<@{user_id}>%"),
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]
