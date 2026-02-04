from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta


@dataclass(frozen=True)
class BusinessCalendar:
    start: time
    end: time

    def is_business_day(self, d: datetime) -> bool:
        # Mon=0 .. Sun=6 ; business day = Mon..Fri
        return d.weekday() < 5

    def clamp_to_business_window(self, dt: datetime) -> datetime:
        ds = datetime(dt.year, dt.month, dt.day, self.start.hour, self.start.minute, 0)
        de = datetime(dt.year, dt.month, dt.day, self.end.hour, self.end.minute, 0)
        if dt < ds:
            return ds
        if dt > de:
            return de
        return dt

    def business_minutes_between(self, a: datetime, b: datetime) -> int:
        """
        Count minutes only within [start,end] on business days.
        a,b are naive datetimes (local wall time).
        """
        if b <= a:
            return 0

        total = 0
        cur = a

        # move cur to next valid business window if needed
        while cur < b:
            if not self.is_business_day(cur):
                # jump to next day 09:00
                nxt = datetime(cur.year, cur.month, cur.day) + timedelta(days=1)
                cur = datetime(nxt.year, nxt.month, nxt.day, self.start.hour, self.start.minute, 0)
                continue

            day_start = datetime(cur.year, cur.month, cur.day, self.start.hour, self.start.minute, 0)
            day_end = datetime(cur.year, cur.month, cur.day, self.end.hour, self.end.minute, 0)

            if cur < day_start:
                cur = day_start
                continue

            if cur >= day_end:
                nxt = datetime(cur.year, cur.month, cur.day) + timedelta(days=1)
                cur = datetime(nxt.year, nxt.month, nxt.day, self.start.hour, self.start.minute, 0)
                continue

            seg_end = min(day_end, b)
            mins = int((seg_end - cur).total_seconds() // 60)
            if mins > 0:
                total += mins
            cur = seg_end

            if cur >= b:
                break

            # if we reached end of day, jump to next day start
            if cur >= day_end:
                nxt = datetime(cur.year, cur.month, cur.day) + timedelta(days=1)
                cur = datetime(nxt.year, nxt.month, nxt.day, self.start.hour, self.start.minute, 0)

        return total
