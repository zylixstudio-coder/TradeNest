"""15m higher-timeframe alignment entry gate."""

from __future__ import annotations

from app.services.order_execution.fifteen_min_filter import (
    direction_from_15m_closes,
    evaluate_15m_alignment_step,
)


def test_direction_from_15m_closes():
    assert direction_from_15m_closes([100.0, 101.0]) == "BULLISH"
    assert direction_from_15m_closes([101.0, 100.0]) == "BEARISH"
    assert direction_from_15m_closes([100.0, 100.0]) == "RANGE"


def test_long_passes_bullish_15m():
    step = evaluate_15m_alignment_step("LONG", [100.0, 102.0], enabled=True)
    assert step.passed is True
    assert step.key == "htf_15m_alignment"


def test_long_fails_bearish_15m():
    step = evaluate_15m_alignment_step("LONG", [102.0, 100.0], enabled=True)
    assert step.passed is False


def test_short_passes_bearish_15m():
    step = evaluate_15m_alignment_step("SHORT", [102.0, 100.0], enabled=True)
    assert step.passed is True


def test_disabled_always_passes():
    step = evaluate_15m_alignment_step("LONG", [102.0, 100.0], enabled=False)
    assert step.passed is True
    assert "disabled" in step.detail


def test_insufficient_bars_fails():
    step = evaluate_15m_alignment_step("LONG", [100.0], enabled=True)
    assert step.passed is False
