from __future__ import annotations

import re
from typing import Dict, List, Tuple
from uuid import uuid4

from app.models.schemas import SlackRawData, SlackThread, SlackMessage, SlackLogData
from app.utils.time import parse_slack_ts, iso_or_empty

_MENTION_RE = re.compile(r"<@([A-Z0-9]+)>")


def _mentions(text: str) -> list[str]:
    return _MENTION_RE.findall(text or "")


def normalize_any_log(data: dict) -> SlackLogData:
    """
    Accept:
      A) existing structured format: {timestamp, threads:[{id, messages...}], members...}
      B) raw slack export-like: {ok, messages:[{ts,thread_ts,user,text,...}], has_more}
    Return normalized SlackLogData with threads/messages.
    """
    if "threads" in data and isinstance(data.get("threads"), list):
        # already normalized-ish
        # ensure message ids exist and mentions extracted
        threads = []
        for t in data.get("threads", []):
            tid = str(t.get("id") or "")
            msgs = []
            for i, m in enumerate(t.get("messages", []) or []):
                mid = str(m.get("id") or f"{tid}_{i}")
                txt = str(m.get("text") or "")
                u = str(m.get("user") or "")
                ts = str(m.get("timestamp") or "")
                msgs.append(
                    SlackMessage(
                        id=mid,
                        timestamp=ts,
                        user=u,
                        text=txt,
                        thread_id=tid,
                        mentions=list(m.get("mentions") or _mentions(txt)),
                        reactions=list(m.get("reactions") or []),
                        intent=m.get("intent"),
                    )
                )
            threads.append(
                SlackThread(
                    id=tid,
                    channel=str(t.get("channel") or ""),
                    topic=str(t.get("topic") or ""),
                    created_at=str(t.get("created_at") or (msgs[0].timestamp if msgs else "")),
                    messages=msgs,
                )
            )
        return SlackLogData(timestamp=str(data.get("timestamp") or ""), threads=threads, members=data.get("members") or [])

    # raw format
    raw = SlackRawData(**data)
    by_thread: Dict[str, List] = {}
    for m in raw.messages:
        by_thread.setdefault(m.thread_ts, []).append(m)

    threads: List[SlackThread] = []
    for thread_ts, msgs in by_thread.items():
        msgs_sorted = sorted(msgs, key=lambda x: float(x.ts))
        created = parse_slack_ts(msgs_sorted[0].ts)
        norm_msgs: List[SlackMessage] = []
        for idx, rm in enumerate(msgs_sorted):
            dt = parse_slack_ts(rm.ts)
            mid = f"{thread_ts}:{rm.ts}:{idx}"
            txt = rm.text or ""
            norm_msgs.append(
                SlackMessage(
                    id=mid,
                    timestamp=dt.astimezone().isoformat(),
                    user=rm.user,
                    text=txt,
                    thread_id=thread_ts,
                    mentions=_mentions(txt),
                    reactions=[],
                    intent=None,
                )
            )
        threads.append(
            SlackThread(
                id=thread_ts,
                channel="",
                topic="",
                created_at=created.astimezone().isoformat(),
                messages=norm_msgs,
            )
        )

    return SlackLogData(timestamp="", threads=threads, members=[])
