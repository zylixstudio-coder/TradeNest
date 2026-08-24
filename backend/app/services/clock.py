from __future__ import annotations

from datetime import datetime, timedelta, timezone


def floor_to_five_minutes(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    floored = current.replace(second=0, microsecond=0)
    return floored - timedelta(minutes=floored.minute % 5)


def next_five_minute_close(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    floored = current.replace(second=0, microsecond=0)
    minute_mod = floored.minute % 5
    if minute_mod == 0:
        return floored + timedelta(minutes=5)
    return floored + timedelta(minutes=(5 - minute_mod))


def should_run_five_minute_cycle(
    now: datetime | None = None, last_cycle_close: datetime | None = None
) -> tuple[bool, datetime]:
    current = now or datetime.now(timezone.utc)
    cycle_close = floor_to_five_minutes(current)
    ready = cycle_close.minute % 5 == 0 and (last_cycle_close is None or cycle_close > last_cycle_close)
    return ready, cycle_close
