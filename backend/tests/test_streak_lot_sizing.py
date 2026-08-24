"""Win/loss ladder lot sizing from closed trade PnL history."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.services.order_execution.streak_lot_sizing import (
    count_consecutive_wins_from_last_closed,
    ladder_lots_from_closed_history,
    lots_from_win_streak,
)


def _session_with_pnls(pnls: list[float]) -> MagicMock:
    session = MagicMock()
    q = session.query.return_value.filter.return_value.order_by.return_value
    q.all.return_value = [(p,) for p in pnls]
    return session


@pytest.mark.parametrize(
    "pnls,expected",
    [
        ([], 0),
        ([-100.0], 0),
        ([500.0], 1),
        ([500.0, 300.0], 2),
        ([-50.0, 500.0, 300.0], 0),
        ([500.0, -50.0, 200.0], 1),
    ],
)
def test_consecutive_wins(pnls, expected):
    assert count_consecutive_wins_from_last_closed(_session_with_pnls(pnls)) == expected


def test_ladder_start_no_trades():
    lots, reason = ladder_lots_from_closed_history([], base_lots=1, max_lots=5)
    assert lots == 1
    assert "no_closed_trades" in reason


def test_ladder_wins_step_up():
    lots, _ = ladder_lots_from_closed_history([100.0], base_lots=1, max_lots=5)
    assert lots == 2
    lots, _ = ladder_lots_from_closed_history([100.0, 200.0, 50.0], base_lots=1, max_lots=5)
    assert lots == 4


def test_ladder_caps_at_max():
    lots, _ = ladder_lots_from_closed_history(
        [100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
        base_lots=1,
        max_lots=5,
    )
    assert lots == 5


def test_ladder_loss_steps_down():
    lots, _ = ladder_lots_from_closed_history(
        [100.0, 100.0, 100.0, -50.0],
        base_lots=1,
        max_lots=5,
    )
    assert lots == 3


def test_ladder_loss_floors_at_base():
    lots, _ = ladder_lots_from_closed_history(
        [100.0, -50.0, -50.0, -50.0],
        base_lots=1,
        max_lots=5,
    )
    assert lots == 1


def test_ladder_user_example_sequence():
    # Trade1 win → next 2; trade2 win → next 3; loss → 2; loss → 1
    lots, _ = ladder_lots_from_closed_history([500.0, 400.0], base_lots=1, max_lots=5)
    assert lots == 3
    lots, _ = ladder_lots_from_closed_history([500.0, 400.0, -100.0], base_lots=1, max_lots=5)
    assert lots == 2
    lots, _ = ladder_lots_from_closed_history([500.0, 400.0, -100.0, -50.0], base_lots=1, max_lots=5)
    assert lots == 1


def test_lots_from_win_streak_disabled():
    lots, reason = lots_from_win_streak(_session_with_pnls([]), {"V1_STREAK_LOT_SIZING_ENABLED": False})
    assert lots == 1
    assert reason == "streak_disabled"


def test_lots_from_win_streak_enabled_first_trade():
    cfg = {
        "V1_STREAK_LOT_SIZING_ENABLED": True,
        "V1_STREAK_BASE_LOTS": 1,
        "V1_STREAK_MAX_LOTS": 5,
    }
    lots, reason = lots_from_win_streak(_session_with_pnls([]), cfg)
    assert lots == 1
    assert "no_closed_trades" in reason


def test_lots_from_win_streak_after_three_wins():
    cfg = {"V1_STREAK_LOT_SIZING_ENABLED": True, "V1_STREAK_MAX_LOTS": 5}
    lots, reason = lots_from_win_streak(_session_with_pnls([100.0, 200.0, 300.0]), cfg)
    assert lots == 4
    assert "ladder_after_3" in reason
