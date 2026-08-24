"""Market-specific session gates (NSE vs MCX)."""

from datetime import datetime, timezone

from app.instrument_profiles import GOLD_MINI_PROFILE, GOLD_PROFILE
from app.services.order_execution.exit_engine import evaluate_exit_version1
from app.services.order_execution.time_sessions import (
    end_of_session_exit_reason,
    past_session_end,
    session_allowed,
    time_risk_multiplier,
)
from app.services.order_execution.version1_spec import Version1TradingParams


def test_nse_session_allows_0915():
    dt = datetime(2026, 6, 1, 3, 45, tzinfo=timezone.utc)  # 09:15 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="NSE")
    assert ok is True
    assert "nse" in reason


def test_nse_session_allows_before_1500():
    dt = datetime(2026, 6, 1, 9, 29, tzinfo=timezone.utc)  # 14:59 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="NSE")
    assert ok is True
    assert reason == "within_regular_session_nse"


def test_nse_session_blocks_at_1500():
    dt = datetime(2026, 6, 1, 9, 30, tzinfo=timezone.utc)  # 15:00 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="NSE")
    assert ok is False
    assert "outside_regular_session_nse" == reason


def test_bse_session_blocks_at_1500():
    dt = datetime(2026, 6, 1, 9, 30, tzinfo=timezone.utc)  # 15:00 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="BSE")
    assert ok is False
    assert "outside_regular_session_nse" == reason


def test_nse_past_session_end_at_1500():
    dt = datetime(2026, 6, 1, 9, 30, tzinfo=timezone.utc)  # 15:00 IST
    assert past_session_end(dt, "Asia/Kolkata", market="NSE") is True
    assert end_of_session_exit_reason("NSE") == "end_of_session_15_00"


def test_mcx_session_blocks_before_0900():
    dt = datetime(2026, 6, 1, 3, 15, tzinfo=timezone.utc)  # 08:45 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="MCX")
    assert ok is False
    assert reason == "outside_regular_session_mcx"


def test_mcx_session_allows_0900():
    dt = datetime(2026, 6, 1, 3, 30, tzinfo=timezone.utc)  # 09:00 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="MCX")
    assert ok is True
    assert reason == "within_regular_session_mcx"


def test_mcx_session_allows_evening_hours():
    dt = datetime(2026, 6, 1, 12, 30, tzinfo=timezone.utc)  # 18:00 IST
    ok, _ = session_allowed(dt, "Asia/Kolkata", market="MCX")
    assert ok is True
    mult, band = time_risk_multiplier(dt, "Asia/Kolkata", market="MCX")
    assert mult == 0.85
    assert band == "closing"


def test_mcx_session_blocks_after_2325():
    dt = datetime(2026, 6, 1, 18, 0, tzinfo=timezone.utc)  # 23:30 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", market="MCX")
    assert ok is False
    assert reason == "outside_regular_session_mcx"


def test_mcx_past_session_end_at_2325():
    dt = datetime(2026, 6, 1, 17, 55, tzinfo=timezone.utc)  # 23:25 IST
    assert past_session_end(dt, "Asia/Kolkata", market="MCX") is True
    assert end_of_session_exit_reason("MCX") == "end_of_session_23_25"


def test_mcx_end_of_session_exit_forces_flat():
    from app.services.order_execution.strategy_params import StrategyParams

    params = Version1TradingParams()
    n = 30
    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=100.0,
        current_stop_price=95.0,
        target_price=110.0,
        risk_per_unit=5.0,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 6, 1, 17, 50, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 17, 55, tzinfo=timezone.utc),  # 23:25 IST
        bar_high=101.0,
        bar_low=99.0,
        bar_close=100.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=[100.5] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        session_market="MCX",
        strategy_params=StrategyParams(),
    )
    assert ex.should_exit is True
    assert ex.reason == "end_of_session_23_25"


def test_gold_profiles_use_mcx_session_gate():
    assert GOLD_PROFILE.default_allow_outside_session is False
    assert GOLD_PROFILE.market == "MCX"
    assert GOLD_MINI_PROFILE.default_allow_outside_session is False
    assert GOLD_MINI_PROFILE.market == "MCX"
