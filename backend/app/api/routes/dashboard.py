from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, List
from statistics import median

from app.models.ui import (
    DashboardView, SelectedLog, LogSlot,
    StagnationPanel, StagnationSummary, StagnationItem,
    ExpertisePanel, ExpertiseRankItem, TopicBadge,
    AgentPanel,
)

from app.services.learning.batch_runner import run_learning_batch
from app.services.execution.engine import detect_alerts
from app.services.logs.loader import load_log_json, list_log_files
from app.services.state import repo

router = APIRouter(prefix="/api", tags=["dashboard"])


# -------------------------
# request
# -------------------------
class DashboardRequest(BaseModel):
    slot: str                  # "09:00" | "12:00" | "15:00"
    force_reingest: bool = False


def infer_log_file(slot: str) -> str:
    mapping = {
        "09:00": "log_0900.json",
        "12:00": "log_1200.json",
        "15:00": "log_1500.json",
    }
    if slot not in mapping:
        raise HTTPException(status_code=400, detail="Invalid slot")
    return mapping[slot]


def severity_from_z(z: float) -> str:
    if z >= 5.0:
        return "critical"
    if z >= 3.0:
        return "warn"
    return "info"


DISPLAY_TOPICS = ["Backend", "Security", "Frontend", "Infrastructure", "Database"]
TOPIC_COLORS = {
    "Backend": "blue",
    "Security": "red",
    "Frontend": "green",
    "Infrastructure": "purple",
    "Database": "yellow",
    "General": "blue",
}


def _topic_color(topic: str) -> str:
    return TOPIC_COLORS.get(topic, "blue")


def _build_log_slots(selected_ts: str) -> list[LogSlot]:
    existing = set(list_log_files())
    slots = [
        ("09:00", "log_0900.json"),
        ("12:00", "log_1200.json"),
        ("15:00", "log_1500.json"),
    ]
    out: list[LogSlot] = []
    for s, lf in slots:
        out.append(LogSlot(slot=s, log_file=lf, timestamp=selected_ts, available=(lf in existing)))
    return out


def _stagnation_summary_from_db() -> tuple[float, float, int]:
    # repo.py に list_user_stats が無い場合は fallback
    if not hasattr(repo, "list_user_stats"):
        return 15.0, 10.0, 0

    stats = repo.list_user_stats()
    if not stats:
        return 15.0, 10.0, 0

    medians = [float(s.get("median") or 0.0) for s in stats if s.get("median") is not None]
    mads = [float(s.get("mad") or 0.0) for s in stats if s.get("mad") is not None]
    ns = [int(s.get("sample_count") or 0) for s in stats]

    median_response = float(median([x for x in medians if x > 0]) if any(x > 0 for x in medians) else 15.0)
    mad_minutes = float(median([x for x in mads if x > 0]) if any(x > 0 for x in mads) else 10.0)
    sample_size = int(median(ns) if ns else 0)
    return median_response, mad_minutes, sample_size


def _aggregate_expertise_nodes() -> list[dict]:
    """
    repo.py が提供する topic/pagerank/edges を使う。
    関数名が違う場合はここで落ちるので、まずは try/except で安全にする。
    """
    try:
        topics = repo.get_topics()
    except Exception:
        topics = []

    # UIで見せたいトピックに絞る（repo側topic名が一致しないなら全部でもOK）
    use_topics = [t for t in topics if t in DISPLAY_TOPICS] or topics

    # edges => help count
    topic_help: Dict[str, Dict[str, int]] = {}
    for t in use_topics:
        try:
            edges = repo.get_edges_for_topic(t)  # {(src,dst): w}
        except Exception:
            edges = {}
        m: Dict[str, int] = {}
        for (src, _dst), w in edges.items():
            m[src] = m.get(src, 0) + int(w)
        topic_help[t] = m

    # pagerank
    per_topic_pr: Dict[str, Dict[str, float]] = {}
    users = set()
    for t in use_topics:
        try:
            pr = repo.get_pagerank(t)
        except Exception:
            pr = {}
        per_topic_pr[t] = pr
        users.update(pr.keys())
        users.update(topic_help.get(t, {}).keys())

    nodes = []
    for u in sorted(users):
        topic_expertise = {t: float(per_topic_pr.get(t, {}).get(u, 0.0)) for t in use_topics}
        pagerank_total = float(sum(topic_expertise.values()))
        total_helps = int(sum(topic_help.get(t, {}).get(u, 0) for t in use_topics))
        nodes.append(
            {
                "user_id": u,
                "name": u,
                "pagerank_score": pagerank_total,
                "topic_expertise": topic_expertise,
                "total_helps": total_helps,
            }
        )
    nodes.sort(key=lambda n: n["pagerank_score"], reverse=True)
    return nodes


async def analyze_for_ui(log_file: str, force_reingest: bool) -> Dict[str, Any]:
    # 取り込み済みスキップ（repo側に list_processed がある前提）
    processed = []
    if hasattr(repo, "list_processed"):
        try:
            processed = repo.list_processed()
        except Exception:
            processed = []

    if (log_file not in processed) or force_reingest:
        try:
            run_learning_batch(log_file)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"run_learning_batch failed: {e}")

    try:
        rawlog = load_log_json(log_file)
        log_ts = rawlog.get("timestamp") or ""
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"load_log_json failed: {e}")

    # stagnation
    try:
        alerts = detect_alerts(limit=20)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"detect_alerts failed: {e}")

    stagnant_threads = []
    for a in alerts:
        thread_id = a.get("thread_id")
        if not thread_id:
            continue

        topic = a.get("topic") or "General"
        target_user = a.get("target_user") or "Unknown"
        holding_minutes = float(a.get("stagnation_minutes", 0))
        z = float(a.get("zscore", 0.0))

        th = {}
        msgs = []
        if hasattr(repo, "get_thread"):
            try:
                th = repo.get_thread(thread_id) or {}
            except Exception:
                th = {}
        if hasattr(repo, "get_thread_messages"):
            try:
                msgs = repo.get_thread_messages(thread_id) or []
            except Exception:
                msgs = []

        channel = th.get("channel") or "Unknown"
        preview = msgs[-1]["text"] if msgs else "（メッセージなし）"

        stagnant_threads.append(
            {
                "thread_id": thread_id,
                "topic": topic,
                "channel": channel,
                "ball_holder": target_user,
                "holding_minutes": holding_minutes,
                "z_score": z,
                "preview_text": preview,
            }
        )

    nodes = _aggregate_expertise_nodes()
    median_response, mad_minutes, sample_size = _stagnation_summary_from_db()

    return {
        "timestamp": log_ts,
        "stagnant_threads": stagnant_threads,
        "expertise_nodes": nodes,
        "summary": {
            "median_response_minutes": median_response,
            "mad_minutes": mad_minutes,
            "sample_size": sample_size,
        },
    }


@router.post("/dashboard", response_model=DashboardView)
async def dashboard(req: DashboardRequest) -> DashboardView:
    log_file = infer_log_file(req.slot)
    raw = await analyze_for_ui(log_file, req.force_reingest)

    selected_ts = raw.get("timestamp") or ""
    log_slots = _build_log_slots(selected_ts)

    # left
    stagnant = raw.get("stagnant_threads", [])
    summary = raw.get("summary", {}) or {}

    stagnation_panel = StagnationPanel(
        summary=StagnationSummary(
            stagnant_count=len(stagnant),
            median_response_minutes=float(summary.get("median_response_minutes", 15.0)),
            mad_minutes=float(summary.get("mad_minutes", 10.0)),
            sample_size=int(summary.get("sample_size", 0)),
        ),
        items=[
            StagnationItem(
                thread_id=t["thread_id"],
                topic=t.get("topic", "General"),
                channel=t.get("channel", "Unknown"),
                severity=severity_from_z(float(t.get("z_score", 0.0))),
                preview_text=t.get("preview_text", "（メッセージなし）"),
                ball_holder_name=t.get("ball_holder", "Unknown"),
                holding_minutes=float(t.get("holding_minutes", 0.0)),
                robust_z=float(t.get("z_score", 0.0)),
            )
            for t in stagnant
        ],
    )

    # right
    nodes = raw.get("expertise_nodes", [])
    nodes_sorted = sorted(nodes, key=lambda n: float(n.get("pagerank_score", 0.0)), reverse=True)

    ranking: List[ExpertiseRankItem] = []
    for i, n in enumerate(nodes_sorted[:10], start=1):
        te: Dict[str, float] = n.get("topic_expertise") or {}
        top = sorted(te.items(), key=lambda kv: float(kv[1]), reverse=True)[:2]
        ranking.append(
            ExpertiseRankItem(
                rank=i,
                user_id=n.get("user_id", "U???"),
                display_name=n.get("name", "Unknown"),
                pagerank=float(n.get("pagerank_score", 0.0)),
                total_helps=int(n.get("total_helps", 0)),
                top_topics=[
                    TopicBadge(
                        topic=topic,
                        color=_topic_color(topic),
                        score=float(score),
                        helps=int(n.get("total_helps", 0)),
                    )
                    for topic, score in top
                ],
            )
        )

    expertise_panel = ExpertisePanel(
        topics=DISPLAY_TOPICS,
        selected_topic="All",
        ranking=ranking,
    )

    return DashboardView(
        selected_log=SelectedLog(slot=req.slot, log_file=log_file, timestamp=selected_ts),
        log_slots=log_slots,
        stagnation_panel=stagnation_panel,
        expertise_panel=expertise_panel,
        agent_panel=AgentPanel(last_rescue=None),
    )
