from __future__ import annotations

import json
from datetime import datetime, timedelta, time
from pathlib import Path
from typing import Tuple

from app.core.config import settings
from app.services.ai.agent import get_gemini
from app.services.ingest.normalize import normalize_any_log
from app.services.learning.expertise import extract_edges, pagerank_by_topic
from app.services.learning.stats import ewma_alpha_from_halflife, median_mad, robust_sigma_from_mad
from app.services.learning.rag import build_parent_text, build_child_text
from app.services.logs.loader import load_log_json
from app.services.state import repo
from app.utils.biztime import BusinessCalendar
from app.utils.time import now_iso, parse_iso, to_naive_local


def _parse_hhmm(s: str) -> time:
    hh, mm = s.split(":")
    return time(int(hh), int(mm), 0)


def _ensure_default_topics():
    # minimal bootstrap
    for t in ["General", "Backend", "Frontend", "Sales", "Infra", "Security"]:
        repo.ensure_topic(t)


def _classify_thread(gemini, thread_msgs: list[dict], allowed_topics: list[str]) -> tuple[str, list[str]]:
    # build text with indices
    lines = []
    for i, m in enumerate(thread_msgs):
        lines.append(f"[{i}] {m['user_id']}: {m['text']}")
    thread_text = "\n".join(lines)

    obj = asyncio_run(gemini.classify_topic_and_intents(thread_text, allowed_topics))
    topic = str(obj.get("topic") or "NEW:General").strip()
    intents = ["#other"] * len(thread_msgs)
    for it in obj.get("intents", []) or []:
        try:
            i = int(it.get("i"))
            intents[i] = str(it.get("intent") or "#other")
        except Exception:
            continue

    if topic.startswith("NEW:"):
        name = topic.replace("NEW:", "").strip() or "General"
        inserted = repo.ensure_topic(name)
        topic = name
    else:
        # ensure exists
        repo.ensure_topic(topic)

    return topic, intents


def asyncio_run(coro):
    """
    ✅ ここは同期関数から呼ばれる前提（/api/batch/run は def）。
    - 既に loop が走っている場合は別スレッド実行で回避（最小の安全策）
    """
    import asyncio
    import threading

    try:
        asyncio.get_running_loop()
        # running loop exists in this thread → run in a new thread
        out = {"v": None, "e": None}

        def _runner():
            try:
                out["v"] = asyncio.run(coro)
            except Exception as e:
                out["e"] = e

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        t.join()
        if out["e"] is not None:
            raise out["e"]
        return out["v"]
    except RuntimeError:
        # no running loop
        return asyncio.run(coro)


def run_learning_batch(log_file: str) -> dict:
    """
    Steps:
      - load log json
      - normalize raw/structured -> internal thread/messages
      - topic/intent classification
      - edges update
      - pagerank update
      - holding events (business minutes) update
      - stats update (EWMA + median/MAD)
      - RAG chunks + embeddings update
    """
    _ensure_default_topics()

    gemini = get_gemini()
    allowed_topics = repo.get_topics()

    data = load_log_json(log_file)
    norm = normalize_any_log(data)

    bc = BusinessCalendar(start=_parse_hhmm(settings.BUSINESS_START), end=_parse_hhmm(settings.BUSINESS_END))

    ing_threads = 0
    ing_msgs = 0
    new_topics = 0
    edges_added = 0
    pr_topics_updated = 0
    holding_added = 0
    user_stats_updated = 0
    rag_added = 0

    # classify + store
    for th in norm.threads:
        msgs = []
        for m in th.messages:
            msgs.append(
                {
                    "msg_id": m.id,
                    "ts": m.timestamp,
                    "user_id": m.user,
                    "text": m.text,
                    "mentions": m.mentions,
                    "intent": m.intent,
                }
            )

        topic, intents = _classify_thread(gemini, msgs, allowed_topics)
        # refresh allowed topics if new was created
        allowed_topics = repo.get_topics()

        # apply intents
        for i, it in enumerate(intents):
            if i < len(th.messages):
                th.messages[i].intent = it
        th.topic = topic

        # upsert thread and messages
        ing_threads += 1
        last_ts = th.messages[-1].timestamp if th.messages else th.created_at
        last_owner = th.messages[-1].user if th.messages else ""
        repo.upsert_thread(th.id, th.created_at, th.topic, th.channel, last_ts, last_owner)

        for m in th.messages:
            repo.upsert_message(
                msg_id=m.id,
                thread_id=th.id,
                ts=m.timestamp,
                user_id=m.user,
                text=m.text,
                mentions=m.mentions,
                intent=m.intent,
            )
            ing_msgs += 1

        # edges
        for (src, dst) in extract_edges(th.topic, repo.get_thread_messages(th.id)):
            edges_added += repo.add_edge(th.topic, src, dst, 1)

        # holding events: simple heuristic
        # define "ball owner" as current message user until:
        #   - next message is from different user AND (next message mentions someone OR intent is #answer/#handoff)
        # This is a demo; can be upgraded with Gemini ball-movement detection.
        tmsgs = repo.get_thread_messages(th.id)
        if len(tmsgs) >= 2:
            seg_owner = tmsgs[0]["user_id"]
            seg_start = parse_iso(tmsgs[0]["ts"])
            for i in range(1, len(tmsgs)):
                cur = tmsgs[i]
                prev = tmsgs[i - 1]
                cur_user = cur["user_id"]
                cur_intent = cur.get("intent") or "#other"
                cur_mentions = cur.get("mentions") or []

                # transfer condition
                transfer = False
                if cur_user != seg_owner and (cur_mentions or cur_intent in ("#answer", "#handoff", "#status")):
                    transfer = True

                if transfer:
                    seg_end = parse_iso(cur["ts"])
                    mins = bc.business_minutes_between(to_naive_local(seg_start), to_naive_local(seg_end))
                    if mins > 0:
                        repo.add_holding_event(th.id, seg_owner, prev["ts"], cur["ts"], mins)
                        holding_added += 1
                        # update wip approx: owner completed segment -> decrement wip (floor 0)
                        w = repo.get_wip(seg_owner)
                        repo.set_wip(seg_owner, max(0, w - 1))
                    seg_owner = cur_user
                    seg_start = seg_end
                    # new owner got task -> increment wip
                    w2 = repo.get_wip(seg_owner)
                    repo.set_wip(seg_owner, w2 + 1)

    # pagerank update per topic touched
    touched_topics = set(t.topic for t in norm.threads if t.topic)
    for topic in touched_topics:
        edges = repo.get_edges_for_topic(topic)
        pr = pagerank_by_topic(edges)
        repo.upsert_pagerank(topic, pr)
        pr_topics_updated += 1

    # stats update per user (EWMA + robust window)
    alpha = ewma_alpha_from_halflife(settings.EWMA_HALFLIFE_HOURS, step_hours=4.0)  # 4h batch
    # gather unique users from ingested messages
    users = set()
    for th in norm.threads:
        for m in th.messages:
            users.add(m.user)

    for u in users:
        samples = repo.list_recent_holding_minutes(u, settings.ROBUST_WINDOW)
        if not samples:
            continue
        med, mad = median_mad([float(x) for x in samples])
        sigma = robust_sigma_from_mad(mad)
        prev = repo.get_user_stats(u)
        if prev:
            mu_prev = float(prev["ewma_mu"])
        else:
            mu_prev = float(samples[0])
        y = float(samples[0])  # most recent
        mu = alpha * mu_prev + (1.0 - alpha) * y
        repo.upsert_user_stats(u, mu, med, mad, sigma, sample_count=len(samples))
        user_stats_updated += 1

    # RAG index update (parent + children) for ingested threads
    # chunks: parent per thread, child per message
    for th in norm.threads:
        tmsgs = repo.get_thread_messages(th.id)
        if not tmsgs:
            continue
        parent_id = f"parent:{th.id}"
        parent_text = build_parent_text(tmsgs)
        repo.upsert_chunk(parent_id, th.id, "parent", parent_text)

        # embed parent + children in one call per thread
        texts = [parent_text]
        child_ids = []
        for m in tmsgs:
            cid = f"child:{m['msg_id']}"
            child_ids.append(cid)
            repo.upsert_chunk(cid, th.id, "child", build_child_text(m))
            texts.append(build_child_text(m))

        vecs = asyncio_run(gemini.embed(texts))
        # vecs[0] is parent
        repo.upsert_embedding(parent_id, vecs[0])
        for i, cid in enumerate(child_ids, start=1):
            repo.upsert_embedding(cid, vecs[i])
        rag_added += 1 + len(child_ids)

    repo.mark_ingested(log_file, norm.timestamp or "")
    return {
        "log_file": log_file,
        "ingested_threads": ing_threads,
        "ingested_messages": ing_msgs,
        "new_topics": new_topics,
        "edges_added": edges_added,
        "pagerank_topics_updated": pr_topics_updated,
        "holding_events_added": holding_added,
        "user_stats_updated": user_stats_updated,
        "rag_chunks_added": rag_added,
        "timestamp": now_iso(),
    }
