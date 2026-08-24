from datetime import datetime, timezone

from app.services.clock import floor_to_five_minutes, should_run_five_minute_cycle


def test_floor_to_five_minutes():
    now = datetime(2026, 4, 29, 10, 7, 41, tzinfo=timezone.utc)
    floored = floor_to_five_minutes(now)
    assert floored.minute == 5
    assert floored.second == 0


def test_should_run_cycle_returns_current_five_minute_close():
    now = datetime(2026, 4, 29, 10, 10, 2, tzinfo=timezone.utc)
    ready, cycle_close = should_run_five_minute_cycle(now)
    assert ready is True
    assert cycle_close.minute == 10


def test_should_not_run_same_cycle_twice():
    now = datetime(2026, 4, 29, 10, 11, 30, tzinfo=timezone.utc)
    first_ready, cycle_close = should_run_five_minute_cycle(now, None)
    second_ready, _ = should_run_five_minute_cycle(now, cycle_close)
    assert first_ready is True
    assert second_ready is False
