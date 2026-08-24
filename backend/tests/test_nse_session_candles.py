from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.services.nse_session_candles import (
    aggregate_mcx_session_10m,
    aggregate_mcx_session_2h,
    aggregate_mcx_session_4h,
    aggregate_nse_session_10m,
    aggregate_nse_session_2h,
    aggregate_nse_session_4h,
)


def _hourly(open_h: int, open_m: int, o: float, h: float, l: float, c: float, day: str = "2026-05-19") -> dict:
    tz = ZoneInfo("Asia/Kolkata")
    dt = datetime.fromisoformat(f"{day}T{open_h:02d}:{open_m:02d}:00").replace(tzinfo=tz)
    return {"date": dt, "open": o, "high": h, "low": l, "close": c, "volume": 0.0}


def _five_minute(open_h: int, open_m: int, o: float, h: float, l: float, c: float, day: str = "2026-05-19") -> dict:
    tz = ZoneInfo("Asia/Kolkata")
    dt = datetime.fromisoformat(f"{day}T{open_h:02d}:{open_m:02d}:00").replace(tzinfo=tz)
    return {"date": dt, "open": o, "high": h, "low": l, "close": c, "volume": 0.0}


def test_morning_4h_aligns_to_0915_1315():
    rows = [
        _hourly(9, 15, 100, 101, 99, 100.5),
        _hourly(10, 15, 100.5, 102, 100, 101),
        _hourly(11, 15, 101, 103, 100.5, 102),
        _hourly(12, 15, 102, 104, 101, 103),
    ]
    now = datetime(2026, 5, 19, 8, 0, tzinfo=timezone.utc)  # 13:30 IST — morning slot closed
    bars = aggregate_nse_session_4h("NIFTY", rows, count=5, now=now)
    assert len(bars) == 1
    assert bars[0].open == 100
    assert bars[0].close == 103
    ist = ZoneInfo("Asia/Kolkata")
    assert bars[0].open_time.astimezone(ist).hour == 9
    assert bars[0].open_time.astimezone(ist).minute == 15
    assert bars[0].close_time.astimezone(ist).hour == 13
    assert bars[0].close_time.astimezone(ist).minute == 15


def test_afternoon_requires_session_end():
    rows = [
        _hourly(13, 15, 103, 104, 102, 103.5),
        _hourly(14, 15, 103.5, 105, 103, 104),
        _hourly(15, 15, 104, 105, 103.5, 104.5),
    ]
    # 14:00 IST — afternoon not complete yet
    early = datetime(2026, 5, 19, 8, 30, tzinfo=timezone.utc)
    assert aggregate_nse_session_4h("NIFTY", rows, count=5, now=early) == []

    # 10:00 UTC = 15:30 IST — session closed
    late = datetime(2026, 5, 19, 10, 0, tzinfo=timezone.utc)
    bars = aggregate_nse_session_4h("NIFTY", rows, count=5, now=late)
    assert len(bars) == 1
    assert bars[0].close == 104.5


def test_does_not_chunk_arbitrary_groups_of_four():
    """Old bug: consecutive hourlies across days were merged blindly."""
    rows = [
        _hourly(12, 15, 1, 2, 1, 1.5, day="2026-05-18"),
        _hourly(13, 15, 1.5, 2, 1, 1.8, day="2026-05-18"),
        _hourly(14, 15, 1.8, 2, 1.5, 1.9, day="2026-05-18"),
        _hourly(15, 15, 1.9, 2, 1.8, 2.0, day="2026-05-18"),
        _hourly(9, 15, 10, 11, 9, 10.5, day="2026-05-19"),
        _hourly(10, 15, 10.5, 11, 10, 10.8, day="2026-05-19"),
        _hourly(11, 15, 10.8, 11.5, 10.5, 11.0, day="2026-05-19"),
        _hourly(12, 15, 11, 12, 10.8, 11.5, day="2026-05-19"),
    ]
    now = datetime(2026, 5, 19, 8, 0, tzinfo=timezone.utc)
    bars = aggregate_nse_session_4h("NIFTY", rows, count=10, now=now)
    # Should get 2026-05-18 afternoon + 2026-05-19 morning, not one bogus 4-bar chunk
    assert len(bars) == 2
    assert bars[-1].open == 10


def test_two_hour_slots_align_and_close():
    rows = [
        _hourly(9, 15, 100, 101, 99, 100.5),
        _hourly(10, 15, 100.5, 102, 100, 101.0),
        _hourly(11, 15, 101.0, 102, 100.5, 101.5),
        _hourly(12, 15, 101.5, 103, 101, 102.0),
        _hourly(13, 15, 102.0, 104, 101.8, 103.0),
        _hourly(14, 15, 103.0, 105, 102.5, 104.0),
    ]
    now = datetime(2026, 5, 19, 9, 50, tzinfo=timezone.utc)  # 15:20 IST
    bars = aggregate_nse_session_2h("NIFTY", rows, count=10, now=now)
    assert len(bars) == 3
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(b.open_time.astimezone(ist).hour, b.open_time.astimezone(ist).minute) for b in bars]
    closes = [(b.close_time.astimezone(ist).hour, b.close_time.astimezone(ist).minute) for b in bars]
    assert opens == [(9, 15), (11, 15), (13, 15)]
    assert closes == [(11, 15), (13, 15), (15, 15)]


def test_two_hour_ignores_incomplete_slot():
    rows = [
        _hourly(13, 15, 102.0, 104, 101.8, 103.0),
        # missing 14:15 -> final 2h slot is incomplete
    ]
    now = datetime(2026, 5, 19, 9, 50, tzinfo=timezone.utc)  # 15:20 IST
    bars = aggregate_nse_session_2h("NIFTY", rows, count=10, now=now)
    assert bars == []


def test_ten_minute_slots_align_and_close():
    rows = [
        _five_minute(9, 15, 100, 101, 99, 100.5),
        _five_minute(9, 20, 100.5, 102, 100, 101.0),
        _five_minute(9, 25, 101.0, 102.5, 100.5, 101.5),
        _five_minute(9, 30, 101.5, 103, 101, 102.0),
    ]
    now = datetime(2026, 5, 19, 4, 10, tzinfo=timezone.utc)  # 09:40 IST
    bars = aggregate_nse_session_10m("NIFTY", rows, count=10, now=now)
    assert len(bars) == 2
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(b.open_time.astimezone(ist).hour, b.open_time.astimezone(ist).minute) for b in bars]
    closes = [(b.close_time.astimezone(ist).hour, b.close_time.astimezone(ist).minute) for b in bars]
    assert opens == [(9, 15), (9, 25)]
    assert closes == [(9, 25), (9, 35)]


def test_ten_minute_ignores_incomplete_slot():
    rows = [
        _five_minute(13, 15, 102.0, 104, 101.8, 103.0),
        # missing 13:20 -> final 10m slot is incomplete
    ]
    now = datetime(2026, 5, 19, 9, 50, tzinfo=timezone.utc)  # 15:20 IST
    bars = aggregate_nse_session_10m("NIFTY", rows, count=10, now=now)
    assert bars == []


def test_mcx_4h_aligns_to_0900_1300():
    rows = [
        _hourly(9, 0, 100, 101, 99, 100.5),
        _hourly(10, 0, 100.5, 102, 100, 101.0),
        _hourly(11, 0, 101.0, 103, 100.5, 102.0),
        _hourly(12, 0, 102.0, 104, 101.0, 103.0),
    ]
    now = datetime(2026, 6, 15, 8, 0, tzinfo=timezone.utc)  # 13:30 IST
    bars = aggregate_mcx_session_4h("GOLD", rows, count=5, now=now)
    assert len(bars) == 1
    assert bars[0].open == 100
    assert bars[0].close == 103.0
    ist = ZoneInfo("Asia/Kolkata")
    assert bars[0].open_time.astimezone(ist).hour == 9
    assert bars[0].open_time.astimezone(ist).minute == 0
    assert bars[0].close_time.astimezone(ist).hour == 13
    assert bars[0].close_time.astimezone(ist).minute == 0


def test_mcx_2h_aligns_to_session_blocks():
    rows = [
        _hourly(9, 0, 100, 101, 99, 100.5, day="2026-06-15"),
        _hourly(10, 0, 100.5, 102, 100, 101.0, day="2026-06-15"),
        _hourly(11, 0, 101.0, 103, 100.5, 102.0, day="2026-06-15"),
        _hourly(12, 0, 102.0, 104, 101.0, 103.0, day="2026-06-15"),
        _hourly(13, 0, 103.0, 105, 102.0, 104.0, day="2026-06-15"),
        _hourly(14, 0, 104.0, 106, 103.0, 105.0, day="2026-06-15"),
    ]
    now = datetime(2026, 6, 15, 10, 0, tzinfo=timezone.utc)  # 15:30 IST
    bars = aggregate_mcx_session_2h("GOLD", rows, count=10, now=now)
    assert len(bars) == 3
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(b.open_time.astimezone(ist).hour, b.open_time.astimezone(ist).minute) for b in bars]
    closes = [(b.close_time.astimezone(ist).hour, b.close_time.astimezone(ist).minute) for b in bars]
    assert opens == [(9, 0), (11, 0), (13, 0)]
    assert closes == [(11, 0), (13, 0), (15, 0)]


def test_mcx_ten_minute_evening_slot_aligns_and_close():
    """MCX trades until 23:30 IST; 10m bars must continue after NSE close."""
    rows = [
        _five_minute(17, 0, 140.0, 141.0, 139.5, 140.5, day="2026-07-02"),
        _five_minute(17, 5, 140.5, 142.0, 140.0, 141.5, day="2026-07-02"),
        _five_minute(17, 10, 141.5, 143.0, 141.0, 142.0, day="2026-07-02"),
        _five_minute(17, 15, 142.0, 143.5, 141.5, 143.0, day="2026-07-02"),
    ]
    now = datetime(2026, 7, 2, 12, 20, tzinfo=timezone.utc)  # 17:50 IST
    bars = aggregate_mcx_session_10m("GOLD MINI", rows, count=10, now=now)
    assert len(bars) == 2
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(b.open_time.astimezone(ist).hour, b.open_time.astimezone(ist).minute) for b in bars]
    closes = [(b.close_time.astimezone(ist).hour, b.close_time.astimezone(ist).minute) for b in bars]
    assert opens == [(17, 0), (17, 10)]
    assert closes == [(17, 10), (17, 20)]
    assert bars[-1].close == 143.0


def test_nse_ten_minute_ignores_post_session_evening_bars():
    """Evening 5m bars must not produce NSE 10m candles after 15:30 IST."""
    rows = [
        _five_minute(17, 0, 140.0, 141.0, 139.5, 140.5, day="2026-07-02"),
        _five_minute(17, 5, 140.5, 142.0, 140.0, 141.5, day="2026-07-02"),
    ]
    now = datetime(2026, 7, 2, 12, 20, tzinfo=timezone.utc)  # 17:50 IST
    bars = aggregate_nse_session_10m("NIFTY", rows, count=10, now=now)
    assert bars == []
