from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from app.core.config import settings
from app.services.ai.agent import get_gemini
from app.services.execution.expert_assign import helper_score, slack_factor_from_wip, pick_best_expert
from app.services.learning.rag import topk_search
from app.services.state import repo
from app.utils.time import now_iso, parse_iso, to_naive_local
from app.utils.biztime import BusinessCalendar
from app.services.learning.rag import build_parent_text


def _parse_hhmm(s: str):
    hh, mm = s.split(":")
    from datetime import time
    return time(int(hh), int(mm), 0)


def calc_z(value: float, mu: float, sigma: float) -> float:
    if sigma <= 0:
        return 0.0
    return (value - mu) / sigma


def detect_alerts(limit: int = 20) -> list[dict]:
    """
    Use latest state: threads table last_ball_owner and last_message_at as proxy.
    Compute "stagnation minutes" from last message timestamp to itself? (need now).
    For demo: use last_message_at as 'asof' and compare to user_stats using holding event samples.
    Practical: use most recent holding sample as y.
    """
    # For demo: we scan user_stats and use their most recent holding minutes as y; compare to mu/sigma.
    alerts = []
    # naive: choose users with stats and last holding minutes
    # We'll use ingested threads and pick last owner as "target".
    # Here: we list threads from DB and compute current holding as difference between last two transfers isn't tracked;
    # so we approximate with most recent holding sample.
    # (This is acceptable for demo because batch creates holding_events.)
    # can't import get_conn from repo, so fallback
    from app.services.state.db import get_conn
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT thread_id, topic, last_message_at, last_ball_owner FROM threads ORDER BY last_message_at DESC LIMIT ?", (int(limit * 3),))
    rows = cur.fetchall()
    conn.close()

    for r in rows:
        thread_id = r["thread_id"]
        topic = r["topic"] or "General"
        target = r["last_ball_owner"] or ""
        if not target:
            continue
        stats = repo.get_user_stats(target)
        if not stats:
            continue
        samples = repo.list_recent_holding_minutes(target, 1)
        if not samples:
            continue
        y = float(samples[0])
        mu = float(stats["ewma_mu"])
        sigma = float(stats["sigma_robust"])
        z = calc_z(y, mu, sigma)
        if z > settings.ZSCORE_THRESHOLD:
            alerts.append(
                {
                    "thread_id": thread_id,
                    "topic": topic,
                    "target_user": target,
                    "stagnation_minutes": int(y),
                    "zscore": round(z, 3),
                    "mu": round(mu, 2),
                    "sigma": round(sigma, 2),
                }
            )

    # dedupe by thread
    seen = set()
    out = []
    for a in alerts:
        if a["thread_id"] in seen:
            continue
        seen.add(a["thread_id"])
        out.append(a)
        if len(out) >= limit:
            break
    return out


async def intervene(thread_id: str) -> dict:
    gemini = get_gemini()

    # load thread messages
    t = repo.get_thread(thread_id)
    if not t:
        return {"error": "Thread not found"}

    topic = t.get("topic") or "General"
    msgs = repo.get_thread_messages(thread_id)
    if not msgs:
        return {"error": "No messages"}

    target_user = t.get("last_ball_owner") or msgs[-1]["user_id"]
    # Self-healing: last 2 days messages involving target (approx)
    two_days_ago = (datetime.now() - timedelta(days=2)).isoformat()
    user_msgs = repo.get_user_messages_in_range(target_user, two_days_ago)

    last2d_text = "\n".join([f"{x['ts']} {x['thread_id']} {x['user_id']}: {x['text']}" for x in user_msgs])[:18000]
    stuck = await gemini.infer_stuck_and_query(last2d_text)
    query = (stuck.get("search_query") or "").strip()

    # RAG search: embed query -> cosine search over all embeddings -> map child->parent
    qv = (await gemini.embed([query]))[0]
    vectors = repo.get_all_embeddings()
    top = topk_search(qv, vectors, k=settings.RAG_TOPK)

    contexts = []
    used_threads = set()
    for cid, score in top:
        ch = repo.get_chunk(cid)
        if not ch:
            continue
        tid = ch["thread_id"]
        if tid in used_threads:
            continue
        parent = repo.get_parent_chunk(tid)
        if parent:
            contexts.append(f"[thread={tid} score={score:.3f}]\n{parent['content']}")
            used_threads.add(tid)

        if len(contexts) >= settings.RAG_TOPK:
            break

    context_text = "\n\n---\n\n".join(contexts)[:20000]
    judge = await gemini.judge_solve_confidence(stuck.get("problem_summary", ""), context_text)
    conf = float(judge.get("confidence") or 0.0)

    # decision
    if conf >= settings.SELF_HEAL_CONF_THRESHOLD:
        answer = await gemini.generate_answer(stuck.get("problem_summary", "") or query, context_text)
        return {
            "thread_id": thread_id,
            "action": "ai_answer",
            "self_heal_confidence": conf,
            "answer": answer,
            "topic": topic,
        }

    # expert escalation
    exclude = repo.get_recent_alert_users(hours=24)
    exclude.add(target_user)

    pr = repo.get_pagerank(topic)
    # build candidates from pagerank users
    candidates = []
    for uid, score in pr.items():
        if uid in exclude:
            continue
        wip = repo.get_wip(uid)
        sf = slack_factor_from_wip(wip)
        hs = helper_score(score, sf)
        candidates.append(
            {
                "user_id": uid,
                "name": uid,
                "display_name": uid,
                "pagerank_score": round(score, 6),
                "wip": wip,
                "slack_factor": round(sf, 4),
                "helper_score": round(hs, 6),
                "topic_helps": 0,
            }
        )

    best = pick_best_expert(candidates, exclude_users=set())
    if not best:
        best = {"error": "No expert candidates", "exclude": list(exclude)}

    # create SBAR
    conversation = "\n".join([f"{m['user_id']}: {m['text']}" for m in msgs])[:12000]
    summary = (stuck.get("problem_summary") or "")[:600]
    # use zscore if available
    stats = repo.get_user_stats(target_user) or {}
    samples = repo.list_recent_holding_minutes(target_user, 1)
    y = float(samples[0]) if samples else 0.0
    mu = float(stats.get("ewma_mu") or 0.0)
    sigma = float(stats.get("sigma_robust") or 0.0)
    z = calc_z(y, mu, sigma)

    thread_info = {
        "topic": topic,
        "target_user": target_user,
        "zscore": round(z, 3),
        "stagnation_minutes": int(y),
        "summary": summary,
        "conversation": conversation,
    }
    sbar = await gemini.generate_sbar(thread_info, best if isinstance(best, dict) else {})

    # record alert to enable exclusion next time
    repo.add_alert(target_user, thread_id, z)

    return {
        "thread_id": thread_id,
        "action": "expert_escalation",
        "self_heal_confidence": conf,
        "topic": topic,
        "expert": best,
        "sbar": sbar,
    }
