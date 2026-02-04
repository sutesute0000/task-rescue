from datetime import datetime, timezone
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")

def now_iso() -> str:
    return datetime.now().isoformat()


def parse_iso(ts: str) -> datetime:
    # "Z" 対応
    if ts.endswith("Z"):
        ts = ts.replace("Z", "+00:00")
    return datetime.fromisoformat(ts)

def parse_slack_ts(ts: str) -> datetime:
    """
    Slack export の ts / thread_ts:
      "1707000000.100000" 形式（UNIX秒 + 小数）
    を datetime(UTC) に変換。
    """
    if ts is None:
        raise ValueError("ts is None")
    s = str(ts).strip()
    if not s:
        raise ValueError("ts is empty")
    sec = float(s)
    return datetime.fromtimestamp(sec, tz=timezone.utc)

def iso_or_empty(dt: datetime | None) -> str:
    """
    datetime -> ISO文字列。Noneなら空文字。
    """
    if dt is None:
        return ""
    try:
        return dt.isoformat()
    except Exception:
        return ""

def to_naive_local(dt: datetime) -> datetime:
    """
    timezone-aware datetime を Asia/Tokyo に変換し、
    tzinfo を外した naive datetime にして返す。
    勤務時間判定などをローカル時間ベースで行うために使う。
    """
    if dt is None:
        raise ValueError("dt is None")

    # dt が naive の場合は「UTC」とみなして扱う（安全側）
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))

    local = dt.astimezone(JST)
    return local.replace(tzinfo=None)