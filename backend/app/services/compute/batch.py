from typing import Optional

from app.models.schemas import SlackThread
from app.utils.time import parse_iso


class StagnationDetector:
    """Rolling MAD / Robust Z-score 的な“最小”滞留検知（デモ用）"""

    ZSCORE_THRESHOLD = 2.0

    @staticmethod
    def calculate_response_time_minutes(thread: SlackThread) -> Optional[float]:
        if len(thread.messages) < 2:
            return None
        first_msg = parse_iso(thread.messages[0].timestamp)
        last_msg = parse_iso(thread.messages[-1].timestamp)
        diff_minutes = (last_msg - first_msg).total_seconds() / 60.0
        # 念のため負値ガード
        return max(diff_minutes, 0.0)

    @staticmethod
    def calculate_median(values: list[float]) -> float:
        if not values:
            return 0.0
        s = sorted(values)
        n = len(s)
        if n % 2 == 0:
            return (s[n // 2 - 1] + s[n // 2]) / 2.0
        return s[n // 2]

    @staticmethod
    def calculate_mad(values: list[float], median: float) -> float:
        if not values:
            return 0.0
        dev = [abs(v - median) for v in values]
        return StagnationDetector.calculate_median(dev)

    @staticmethod
    def robust_zscore(value: float, median: float, mad: float) -> float:
        if mad == 0:
            return 0.0
        return 0.6745 * (value - median) / mad

    @staticmethod
    def identify_ball_holder(thread: SlackThread) -> Optional[str]:
        if not thread.messages:
            return None
        for msg in reversed(thread.messages):
            if msg.mentions:
                return msg.mentions[0]
        if len(thread.messages) > 1:
            return thread.messages[-1].user
        return None

    @classmethod
    def detect_stagnation(cls, threads: list[SlackThread]) -> dict:
        # thread_id -> response_time_minutes の形で対応を崩さない
        rt_map: dict[str, float] = {}
        for t in threads:
            rt = cls.calculate_response_time_minutes(t)
            if rt is not None:
                rt_map[t.id] = rt

        response_times = list(rt_map.values())
        if not response_times:
            return {"stagnant_threads": [], "stats": {"median": 0, "mad": 0, "sample_size": 0}}

        median = cls.calculate_median(response_times)
        mad = cls.calculate_mad(response_times, median)

        stagnant_threads = []
        for thread in threads:
            rt = rt_map.get(thread.id)
            if rt is None:
                continue

            z = cls.robust_zscore(rt, median, mad)
            if z > cls.ZSCORE_THRESHOLD:
                questioner = thread.messages[0].user if thread.messages else None
                stagnant_threads.append(
                    {
                        "thread_id": thread.id,
                        "topic": thread.topic,
                        "channel": thread.channel,
                        "stagnation_minutes": int(rt),
                        "robust_zscore": round(z, 2),
                        "ball_holder": cls.identify_ball_holder(thread),
                        "questioner": questioner,
                        "messages": [m.model_dump() for m in thread.messages],
                    }
                )

        return {
            "stagnant_threads": stagnant_threads,
            "stats": {"median": round(median, 1), "mad": round(mad, 2), "sample_size": len(response_times)},
        }
