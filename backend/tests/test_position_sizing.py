from app.services.order_execution.position_sizing import (
    lots_from_version1_equity_risk,
    quantity_lots_after_drawdown,
)


def test_drawdown_reduces_one_lot_at_15pct():
    lots, dd, tag = quantity_lots_after_drawdown(
        3,
        peak_equity_inr=100.0,
        current_equity_inr=84.0,
        reduce_threshold_pct=0.15,
        reset_threshold_pct=0.25,
    )
    assert dd > 0.15
    assert lots == 2
    assert "minus_one" in tag


def test_drawdown_resets_to_one_lot_at_25pct():
    lots, dd, tag = quantity_lots_after_drawdown(
        5,
        peak_equity_inr=100.0,
        current_equity_inr=74.0,
        reduce_threshold_pct=0.15,
        reset_threshold_pct=0.25,
    )
    assert dd >= 0.25
    assert lots == 1
    assert "reset" in tag


def test_risk_sized_lots_from_equity_and_cap():
    # 1e6 equity, 2% risk -> 20k INR; risk_per_unit 20 pts, lot 75 -> 1500 INR per lot -> 13 lots
    lots = lots_from_version1_equity_risk(
        1_000_000.0,
        0.02,
        20.0,
        75,
        max_lots_cap=100,
    )
    assert lots == 13
    capped = lots_from_version1_equity_risk(
        1_000_000.0,
        0.02,
        20.0,
        75,
        max_lots_cap=5,
    )
    assert capped == 5


def test_no_drawdown_keeps_baseline():
    lots, dd, tag = quantity_lots_after_drawdown(
        2,
        peak_equity_inr=100.0,
        current_equity_inr=95.0,
        reduce_threshold_pct=0.15,
        reset_threshold_pct=0.25,
    )
    assert lots == 2
    assert dd < 0.15
