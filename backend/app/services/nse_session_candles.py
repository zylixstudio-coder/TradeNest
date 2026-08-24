"""
NSE cash-session candle alignment (IST).

4H bars anchor to the regular session open (09:15):
  - Morning: 09:15–13:15 (four 1H bars: 09:15, 10:15, 11:15, 12:15)
  - Afternoon: 13:15–15:30 (three 1H bars: 13:15, 14:15, 15:15)
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .dto import CandleDTO

NSE_SESSION_OPEN = time(9, 15)
NSE_SESSION_CLOSE = time(15, 30)
MORNING_4H_END = time(13, 15)

MCX_SESSION_OPEN = time(9, 0)
MCX_SESSION_CLOSE = time(23, 30)

# Kite 1H bar open times (IST) for each 4H slot.
MORNING_HOURLY_OPENS = (time(9, 15), time(10, 15), time(11, 15), time(12, 15))
AFTERNOON_HOURLY_OPENS = (time(13, 15), time(14, 15), time(15, 15))

# Session-aligned 2H slots from hourly bars. We intentionally ignore the final
# 15:15-15:30 stub because it is not a full two-hour candle.
TWO_HOUR_SLOT_DEFS: tuple[tuple[str, time, time, tuple[time, time]], ...] = (
    ("slot_09_15", time(9, 15), time(11, 15), (time(9, 15), time(10, 15))),
    ("slot_11_15", time(11, 15), time(13, 15), (time(11, 15), time(12, 15))),
    ("slot_13_15", time(13, 15), time(15, 15), (time(13, 15), time(14, 15))),
)


def _generate_session_slot_defs(
    session_open: time,
    session_close: time,
    slot_minutes: int,
    subslot_minutes: int,
) -> tuple[tuple[str, time, time, tuple[time, ...]], ...]:
    """Generate session-aligned slot definitions with full bars only."""
    base = datetime.combine(date(2000, 1, 1), session_open)
    end = datetime.combine(date(2000, 1, 1), session_close)
    out: list[tuple[str, time, time, tuple[time, ...]]] = []
    while base + timedelta(minutes=slot_minutes) <= end:
        open_t = base.time().replace(second=0, microsecond=0)
        close_t = (base + timedelta(minutes=slot_minutes)).time().replace(second=0, microsecond=0)
        expected = tuple(
            (base + timedelta(minutes=i * subslot_minutes)).time().replace(second=0, microsecond=0)
            for i in range(slot_minutes // subslot_minutes)
        )
        out.append((f"slot_{open_t.hour:02d}_{open_t.minute:02d}", open_t, close_t, expected))
        base += timedelta(minutes=slot_minutes)
    return tuple(out)


TEN_MINUTE_SLOT_DEFS: tuple[tuple[str, time, time, tuple[time, ...]], ...] = tuple(
    _generate_session_slot_defs(NSE_SESSION_OPEN, NSE_SESSION_CLOSE, 10, 5)
)

MCX_TEN_MINUTE_SLOT_DEFS: tuple[tuple[str, time, time, tuple[time, ...]], ...] = tuple(
    _generate_session_slot_defs(MCX_SESSION_OPEN, MCX_SESSION_CLOSE, 10, 5)
)


def _local_dt(d: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(d, t, tzinfo=tz)


def _bar_local_open(row: dict, tz: ZoneInfo) -> datetime:
    dt = row["date"]
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def _session_date(local_open: datetime) -> date:
    """Calendar date of the NSE session this hourly bar belongs to."""
    if local_open.time() < NSE_SESSION_OPEN:
        return local_open.date() - timedelta(days=1)
    return local_open.date()


def _session_date_for_open(local_open: datetime, session_open: time) -> date:
    """Calendar date of the session this hourly bar belongs to."""
    if local_open.time() < session_open:
        return local_open.date() - timedelta(days=1)
    return local_open.date()


def _aggregate_slot(
    symbol: str,
    session_day: date,
    slot: str,
    hourlies: list[dict],
    tz: ZoneInfo,
) -> CandleDTO | None:
    if not hourlies:
        return None
    if slot == "morning":
        open_local = _local_dt(session_day, NSE_SESSION_OPEN, tz)
        close_local = _local_dt(session_day, MORNING_4H_END, tz)
    else:
        open_local = _local_dt(session_day, MORNING_4H_END, tz)
        close_local = _local_dt(session_day, NSE_SESSION_CLOSE, tz)

    open_utc = open_local.astimezone(timezone.utc)
    close_utc = close_local.astimezone(timezone.utc)
    return CandleDTO(
        symbol=symbol,
        timeframe="4h",
        open_time=open_utc,
        close_time=close_utc,
        open=float(hourlies[0]["open"]),
        high=max(float(h["high"]) for h in hourlies),
        low=min(float(h["low"]) for h in hourlies),
        close=float(hourlies[-1]["close"]),
        volume=sum(float(h["volume"]) for h in hourlies),
        is_closed=True,
    )


def _slot_complete(session_day: date, slot: str, now_local: datetime, hourlies: list[dict]) -> bool:
    if slot == "morning":
        expected = MORNING_HOURLY_OPENS
        deadline = _local_dt(session_day, MORNING_4H_END, now_local.tzinfo)
    else:
        expected = AFTERNOON_HOURLY_OPENS
        deadline = _local_dt(session_day, NSE_SESSION_CLOSE, now_local.tzinfo)

    if len(hourlies) < len(expected):
        return False
    got = {h.astimezone(now_local.tzinfo).time().replace(second=0, microsecond=0) for h in hourlies}
    if not all(t in got for t in expected):
        return False
    return now_local >= deadline


def aggregate_nse_session_4h(
    symbol: str,
    hourly_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """
    Build closed NSE-aligned 4H candles from Kite 1H rows (newest last).
    """
    if not hourly_rows or count <= 0:
        return []

    tz = ZoneInfo(app_timezone)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)

    # session_day -> slot -> list of (local_open, row)
    buckets: dict[tuple[date, str], list[tuple[datetime, dict]]] = {}

    for row in hourly_rows:
        local_open = _bar_local_open(row, tz)
        t = local_open.time().replace(second=0, microsecond=0)
        session_day = _session_date(local_open)

        if t in MORNING_HOURLY_OPENS:
            slot = "morning"
        elif t in AFTERNOON_HOURLY_OPENS:
            slot = "afternoon"
        else:
            continue

        key = (session_day, slot)
        buckets.setdefault(key, []).append((local_open, row))

    candles: list[CandleDTO] = []
    for (session_day, slot) in sorted(buckets.keys()):
        entries = sorted(buckets[(session_day, slot)], key=lambda x: x[0])
        hourlies = [row for _, row in entries]
        if not _slot_complete(session_day, slot, now_local, [e[0] for e in entries]):
            continue
        bar = _aggregate_slot(symbol, session_day, slot, hourlies, tz)
        if bar is not None:
            candles.append(bar)

    candles.sort(key=lambda c: c.open_time)
    return candles[-count:]


def _aggregate_2h_slot(
    symbol: str,
    session_day: date,
    slot_name: str,
    hourlies: list[dict],
    tz: ZoneInfo,
) -> CandleDTO | None:
    if not hourlies:
        return None
    slot = next((x for x in TWO_HOUR_SLOT_DEFS if x[0] == slot_name), None)
    if slot is None:
        return None
    _, open_t, close_t, _expected = slot
    open_local = _local_dt(session_day, open_t, tz)
    close_local = _local_dt(session_day, close_t, tz)
    open_utc = open_local.astimezone(timezone.utc)
    close_utc = close_local.astimezone(timezone.utc)
    return CandleDTO(
        symbol=symbol,
        timeframe="2h",
        open_time=open_utc,
        close_time=close_utc,
        open=float(hourlies[0]["open"]),
        high=max(float(h["high"]) for h in hourlies),
        low=min(float(h["low"]) for h in hourlies),
        close=float(hourlies[-1]["close"]),
        volume=sum(float(h["volume"]) for h in hourlies),
        is_closed=True,
    )


def _slot_2h_complete(session_day: date, slot_name: str, now_local: datetime, local_opens: list[datetime]) -> bool:
    slot = next((x for x in TWO_HOUR_SLOT_DEFS if x[0] == slot_name), None)
    if slot is None:
        return False
    _name, _open_t, close_t, expected = slot
    if len(local_opens) < len(expected):
        return False
    got = {h.astimezone(now_local.tzinfo).time().replace(second=0, microsecond=0) for h in local_opens}
    if not all(t in got for t in expected):
        return False
    deadline = _local_dt(session_day, close_t, now_local.tzinfo)
    return now_local >= deadline


def aggregate_nse_session_2h(
    symbol: str,
    hourly_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """
    Build closed NSE-aligned 2H candles from Kite 1H rows (newest last).
    Slots: 09:15-11:15, 11:15-13:15, 13:15-15:15 IST.
    """
    if not hourly_rows or count <= 0:
        return []

    tz = ZoneInfo(app_timezone)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)

    # session_day -> slot_name -> list of (local_open, row)
    buckets: dict[tuple[date, str], list[tuple[datetime, dict]]] = {}
    slot_by_open: dict[time, str] = {}
    for slot_name, _open_t, _close_t, expected in TWO_HOUR_SLOT_DEFS:
        for t in expected:
            slot_by_open[t] = slot_name

    for row in hourly_rows:
        local_open = _bar_local_open(row, tz)
        t = local_open.time().replace(second=0, microsecond=0)
        session_day = _session_date(local_open)
        slot_name = slot_by_open.get(t)
        if slot_name is None:
            continue
        key = (session_day, slot_name)
        buckets.setdefault(key, []).append((local_open, row))

    candles: list[CandleDTO] = []
    for (session_day, slot_name) in sorted(buckets.keys()):
        entries = sorted(buckets[(session_day, slot_name)], key=lambda x: x[0])
        local_opens = [e[0] for e in entries]
        hourlies = [e[1] for e in entries]
        if not _slot_2h_complete(session_day, slot_name, now_local, local_opens):
            continue
        bar = _aggregate_2h_slot(symbol, session_day, slot_name, hourlies, tz)
        if bar is not None:
            candles.append(bar)

    candles.sort(key=lambda c: c.open_time)
    return candles[-count:]


def _aggregate_generic_hourly_session(
    symbol: str,
    hourly_rows: list[dict],
    count: int,
    *,
    app_timezone: str,
    now: datetime | None,
    session_open: time,
    session_close: time,
    slot_minutes: int,
    subslot_minutes: int,
    timeframe_label: str,
) -> list[CandleDTO]:
    if not hourly_rows or count <= 0:
        return []

    tz = ZoneInfo(app_timezone)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    slot_defs = _generate_session_slot_defs(session_open, session_close, slot_minutes, subslot_minutes)
    slot_by_open: dict[time, str] = {}
    for slot_name, _open_t, _close_t, expected in slot_defs:
        for t in expected:
            slot_by_open[t] = slot_name

    buckets: dict[tuple[date, str], list[tuple[datetime, dict]]] = {}
    for row in hourly_rows:
        local_open = _bar_local_open(row, tz)
        t = local_open.time().replace(second=0, microsecond=0)
        session_day = _session_date_for_open(local_open, session_open)
        slot_name = slot_by_open.get(t)
        if slot_name is None:
            continue
        key = (session_day, slot_name)
        buckets.setdefault(key, []).append((local_open, row))

    candles: list[CandleDTO] = []
    for (session_day, slot_name) in sorted(buckets.keys()):
        slot = next((x for x in slot_defs if x[0] == slot_name), None)
        if slot is None:
            continue
        _name, _open_t, close_t, expected = slot
        entries = sorted(buckets[(session_day, slot_name)], key=lambda x: x[0])
        local_opens = [e[0] for e in entries]
        hourlies = [e[1] for e in entries]
        if len(local_opens) < len(expected):
            continue
        got = {h.astimezone(now_local.tzinfo).time().replace(second=0, microsecond=0) for h in local_opens}
        if not all(t in got for t in expected):
            continue
        deadline = _local_dt(session_day, close_t, now_local.tzinfo)
        if now_local < deadline:
            continue
        open_local = _local_dt(session_day, _open_t, tz)
        close_local = _local_dt(session_day, close_t, tz)
        candles.append(
            CandleDTO(
                symbol=symbol,
                timeframe=timeframe_label,
                open_time=open_local.astimezone(timezone.utc),
                close_time=close_local.astimezone(timezone.utc),
                open=float(hourlies[0]["open"]),
                high=max(float(h["high"]) for h in hourlies),
                low=min(float(h["low"]) for h in hourlies),
                close=float(hourlies[-1]["close"]),
                volume=sum(float(h["volume"]) for h in hourlies),
                is_closed=True,
            )
        )

    candles.sort(key=lambda c: c.open_time)
    return candles[-count:]


def aggregate_mcx_session_4h(
    symbol: str,
    hourly_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """Build closed MCX-aligned 4H candles from hourly rows."""
    return _aggregate_generic_hourly_session(
        symbol,
        hourly_rows,
        count,
        app_timezone=app_timezone,
        now=now,
        session_open=MCX_SESSION_OPEN,
        session_close=MCX_SESSION_CLOSE,
        slot_minutes=240,
        subslot_minutes=60,
        timeframe_label="4h",
    )


def aggregate_mcx_session_2h(
    symbol: str,
    hourly_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """Build closed MCX-aligned 2H candles from hourly rows."""
    return _aggregate_generic_hourly_session(
        symbol,
        hourly_rows,
        count,
        app_timezone=app_timezone,
        now=now,
        session_open=MCX_SESSION_OPEN,
        session_close=MCX_SESSION_CLOSE,
        slot_minutes=120,
        subslot_minutes=60,
        timeframe_label="2h",
    )


def _aggregate_generic_5m_session(
    symbol: str,
    five_min_rows: list[dict],
    count: int,
    *,
    app_timezone: str,
    now: datetime | None,
    session_open: time,
    session_close: time,
    slot_minutes: int,
    subslot_minutes: int,
    timeframe_label: str,
) -> list[CandleDTO]:
    """Build closed session-aligned candles from 5M rows (newest last)."""
    if not five_min_rows or count <= 0:
        return []

    tz = ZoneInfo(app_timezone)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    slot_defs = _generate_session_slot_defs(session_open, session_close, slot_minutes, subslot_minutes)
    slot_by_open: dict[time, str] = {}
    for slot_name, _open_t, _close_t, expected in slot_defs:
        for t in expected:
            slot_by_open[t] = slot_name

    buckets: dict[tuple[date, str], list[tuple[datetime, dict]]] = {}
    for row in five_min_rows:
        local_open = _bar_local_open(row, tz)
        t = local_open.time().replace(second=0, microsecond=0)
        session_day = _session_date_for_open(local_open, session_open)
        slot_name = slot_by_open.get(t)
        if slot_name is None:
            continue
        key = (session_day, slot_name)
        buckets.setdefault(key, []).append((local_open, row))

    candles: list[CandleDTO] = []
    for (session_day, slot_name) in sorted(buckets.keys()):
        slot = next((x for x in slot_defs if x[0] == slot_name), None)
        if slot is None:
            continue
        _name, open_t, close_t, expected = slot
        entries = sorted(buckets[(session_day, slot_name)], key=lambda x: x[0])
        local_opens = [e[0] for e in entries]
        rows = [e[1] for e in entries]
        if len(local_opens) < len(expected):
            continue
        got = {h.astimezone(now_local.tzinfo).time().replace(second=0, microsecond=0) for h in local_opens}
        if not all(t in got for t in expected):
            continue
        deadline = _local_dt(session_day, close_t, now_local.tzinfo)
        if now_local < deadline:
            continue
        open_local = _local_dt(session_day, open_t, tz)
        close_local = _local_dt(session_day, close_t, tz)
        candles.append(
            CandleDTO(
                symbol=symbol,
                timeframe=timeframe_label,
                open_time=open_local.astimezone(timezone.utc),
                close_time=close_local.astimezone(timezone.utc),
                open=float(rows[0]["open"]),
                high=max(float(h["high"]) for h in rows),
                low=min(float(h["low"]) for h in rows),
                close=float(rows[-1]["close"]),
                volume=sum(float(h["volume"]) for h in rows),
                is_closed=True,
            )
        )

    candles.sort(key=lambda c: c.open_time)
    return candles[-count:]


def aggregate_nse_session_10m(
    symbol: str,
    five_min_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """
    Build closed NSE-aligned 10M candles from Kite 5M rows (newest last).
    Slots follow the regular session open in 10-minute increments.
    """
    return _aggregate_generic_5m_session(
        symbol,
        five_min_rows,
        count,
        app_timezone=app_timezone,
        now=now,
        session_open=NSE_SESSION_OPEN,
        session_close=NSE_SESSION_CLOSE,
        slot_minutes=10,
        subslot_minutes=5,
        timeframe_label="10m",
    )


def aggregate_mcx_session_10m(
    symbol: str,
    five_min_rows: list[dict],
    count: int,
    *,
    app_timezone: str = "Asia/Kolkata",
    now: datetime | None = None,
) -> list[CandleDTO]:
    """Build closed MCX-aligned 10M candles from 5M rows (09:00–23:30 IST)."""
    return _aggregate_generic_5m_session(
        symbol,
        five_min_rows,
        count,
        app_timezone=app_timezone,
        now=now,
        session_open=MCX_SESSION_OPEN,
        session_close=MCX_SESSION_CLOSE,
        slot_minutes=10,
        subslot_minutes=5,
        timeframe_label="10m",
    )
