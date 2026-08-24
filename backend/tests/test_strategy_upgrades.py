"""Tests for strategy upgrades (market-day filter, sandbox, mean reversion, exits)."""

from datetime import datetime, timezone

from app.services.indicators import bollinger_bands, rsi
from app.services.order_execution.entry_stack import evaluate_six_condition_stack
from app.services.order_execution.exit_engine import evaluate_exit_version1
from app.services.order_execution.market_day_classifier import (
    MarketDayClassification,
    classify_market_day,
    is_confirmed_trend_regime,
)
from app.services.order_execution.mean_reversion import evaluate_mean_reversion_signal
from app.services.order_execution.signal_engine import evaluate_trade_signal
from app.services.order_execution.strategy_params import StrategyParams
from app.services.order_execution.version1_spec import Version1TradingParams
from app.services.regime_engine import RegimeDecision


def _flat_ohlc(n: int = 50, base: float = 100.0):
    highs = [base + 0.5 for _ in range(n)]
    lows = [base - 0.5 for _ in range(n)]
    closes = [base for _ in range(n)]
    return highs, lows, closes


def test_tier1_overrides_compressed_range_day():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    now = datetime(2026, 6, 2, 6, 0, tzinfo=timezone.utc)
    hourly_times = [
        datetime(2026, 5, d, 5, 15, tzinfo=timezone.utc) for d in (26, 27, 28, 29, 30)
    ]
    result = classify_market_day(
        decision=decision,
        highs_5m=[100.2],
        lows_5m=[99.8],
        open_times_5m=[datetime(2026, 6, 2, 4, 0, tzinfo=timezone.utc)],
        hourly_highs=[101.0, 102.0, 103.0, 104.0, 105.0],
        hourly_lows=[95.0, 96.0, 97.0, 98.0, 99.0],
        hourly_open_times=hourly_times,
        now_utc=now,
        app_timezone="Asia/Kolkata",
        params=StrategyParams(range_day_ratio_threshold=0.5, tier12_overrides_range_day=True),
    )
    assert result.day_type == "STRONG_TREND"
    assert result.block_directional is False
    assert is_confirmed_trend_regime(decision)


def test_classify_market_day_range_on_compression():
    decision = RegimeDecision(
        tier="TIER_3",
        macro_direction="BULLISH",
        confirmation_passed=False,
        details={},
    )
    now = datetime(2026, 6, 2, 6, 0, tzinfo=timezone.utc)  # 11:30 IST
    # Prior days wide range; today tiny range on 5m.
    hourly_times = [
        datetime(2026, 5, d, 5, 15, tzinfo=timezone.utc) for d in (26, 27, 28, 29, 30)
    ]
    hourly_highs = [101.0, 102.0, 103.0, 104.0, 105.0]
    hourly_lows = [95.0, 96.0, 97.0, 98.0, 99.0]
    open_times_5m = [datetime(2026, 6, 2, 4, 0, tzinfo=timezone.utc)]
    result = classify_market_day(
        decision=decision,
        highs_5m=[100.2],
        lows_5m=[99.8],
        open_times_5m=open_times_5m,
        hourly_highs=hourly_highs,
        hourly_lows=hourly_lows,
        hourly_open_times=hourly_times,
        now_utc=now,
        app_timezone="Asia/Kolkata",
        params=StrategyParams(range_day_ratio_threshold=0.5, tier12_overrides_range_day=False),
    )
    assert result.day_type == "RANGE"
    assert result.block_directional is True


def test_classify_market_day_event_risk():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    now = datetime(2026, 6, 2, 6, 0, tzinfo=timezone.utc)
    params = StrategyParams(event_risk_dates=frozenset({"2026-06-02"}))
    result = classify_market_day(
        decision=decision,
        highs_5m=[100.0],
        lows_5m=[99.0],
        open_times_5m=[],
        hourly_highs=[],
        hourly_lows=[],
        hourly_open_times=[],
        now_utc=now,
        app_timezone="Asia/Kolkata",
        params=params,
    )
    assert result.day_type == "EVENT_RISK"
    assert result.block_directional is True


def test_sandbox_allows_tier3_entry():
    decision = RegimeDecision(
        tier="TIER_3",
        macro_direction="BEARISH",
        confirmation_passed=True,
        details={},
    )
    highs, lows, closes = _flat_ohlc()
    params = Version1TradingParams()
    strategy = StrategyParams(
        sandbox_mode=True,
        sandbox_allow_tier3=True,
        sandbox_skip_atr_expansion=True,
    )
    market_day = MarketDayClassification(
        day_type="STRONG_TREND",
        block_directional=False,
        allow_mean_reversion=False,
        risk_size_multiplier=1.0,
        detail="test",
    )
    steps, _, side = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        strategy_params=strategy,
        market_day=market_day,
    )
    regime_step = next(s for s in steps if s.key == "regime_alignment")
    atr_step = next(s for s in steps if s.key == "atr_expansion")
    assert regime_step.passed is True
    assert side == "SHORT"
    assert atr_step.passed is True
    assert "sandbox_skip" in atr_step.detail


def test_vwap_entry_gate_passes_long_above_vwap():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    n = 30
    highs = [100.5 + i * 0.1 for i in range(n)]
    lows = [99.5 + i * 0.1 for i in range(n)]
    closes = [100.0 + i * 0.1 for i in range(n)]
    volumes = [100.0 for _ in range(n)]

    ev = evaluate_trade_signal(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        {
            "SANDBOX_MODE": True,
            "SANDBOX_SKIP_ATR_EXPANSION": True,
            "V1_REQUIRE_BOS_ENTRY": False,
            "V1_REQUIRE_15M_ALIGNMENT": False,
            "V1_REQUIRE_VWAP_ENTRY": True,
            "V1_VWAP_WINDOW": 10,
            "V1_MARKET_DAY_CLASSIFIER_ENABLED": False,
            "V1_FIXED_STOP_LOSS_PCT": 1.0,
            "V1_GREEKS_SKIP_IF_MISSING": True,
        },
        entry_highs=highs,
        entry_lows=lows,
        entry_closes=closes,
        entry_volumes=volumes,
    )

    vwap_step = next(step for step in ev.steps if step["key"] == "vwap_entry")
    assert vwap_step["passed"] is True
    assert ev.all_passed is True


def test_vwap_entry_gate_blocks_long_below_vwap():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    n = 30
    highs = [100.5 for _ in range(n - 1)] + [95.5]
    lows = [99.5 for _ in range(n - 1)] + [94.5]
    closes = [100.0 for _ in range(n - 1)] + [95.0]
    volumes = [100.0 for _ in range(n)]

    ev = evaluate_trade_signal(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        {
            "SANDBOX_MODE": True,
            "SANDBOX_SKIP_ATR_EXPANSION": True,
            "V1_REQUIRE_BOS_ENTRY": False,
            "V1_REQUIRE_15M_ALIGNMENT": False,
            "V1_REQUIRE_VWAP_ENTRY": True,
            "V1_VWAP_WINDOW": 10,
            "V1_MARKET_DAY_CLASSIFIER_ENABLED": False,
            "V1_FIXED_STOP_LOSS_PCT": 1.0,
            "V1_GREEKS_SKIP_IF_MISSING": True,
        },
        entry_highs=highs,
        entry_lows=lows,
        entry_closes=closes,
        entry_volumes=volumes,
    )

    vwap_step = next(step for step in ev.steps if step["key"] == "vwap_entry")
    assert vwap_step["passed"] is False
    assert ev.all_passed is False


def test_missing_greeks_blocks_options_by_default():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    n = 30
    highs = [100.5 + i * 0.1 for i in range(n)]
    lows = [99.5 + i * 0.1 for i in range(n)]
    closes = [100.0 + i * 0.1 for i in range(n)]

    ev = evaluate_trade_signal(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        {
            "SANDBOX_MODE": True,
            "SANDBOX_SKIP_ATR_EXPANSION": True,
            "V1_REQUIRE_BOS_ENTRY": False,
            "V1_REQUIRE_15M_ALIGNMENT": False,
            "V1_MARKET_DAY_CLASSIFIER_ENABLED": False,
            "V1_FIXED_STOP_LOSS_PCT": 1.0,
            "TRADE_INSTRUMENT_MODE": "options",
        },
        entry_highs=highs,
        entry_lows=lows,
        entry_closes=closes,
    )

    greeks_step = next(step for step in ev.steps if step["key"] == "greeks_filter")
    assert greeks_step["passed"] is False
    assert greeks_step["detail"] == "greeks_missing"
    assert ev.all_passed is False


def test_missing_greeks_do_not_block_futures_mode():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    n = 30
    highs = [100.5 + i * 0.1 for i in range(n)]
    lows = [99.5 + i * 0.1 for i in range(n)]
    closes = [100.0 + i * 0.1 for i in range(n)]

    ev = evaluate_trade_signal(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        {
            "SANDBOX_MODE": True,
            "SANDBOX_SKIP_ATR_EXPANSION": True,
            "V1_REQUIRE_BOS_ENTRY": False,
            "V1_REQUIRE_15M_ALIGNMENT": False,
            "V1_MARKET_DAY_CLASSIFIER_ENABLED": False,
            "V1_FIXED_STOP_LOSS_PCT": 1.0,
            "TRADE_INSTRUMENT_MODE": "futures",
        },
        entry_highs=highs,
        entry_lows=lows,
        entry_closes=closes,
    )

    greeks_step = next(step for step in ev.steps if step["key"] == "greeks_filter")
    assert greeks_step["passed"] is True
    assert greeks_step["detail"] == "greeks_not_applicable_futures"
    assert ev.all_passed is True


def test_entry_stack_reports_custom_entry_timeframe():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    n = 20
    highs = [100 + i * 0.1 for i in range(n)]
    lows = [99.5 + i * 0.1 for i in range(n)]
    closes = [99.8 + i * 0.1 for i in range(n)]
    params = Version1TradingParams()
    steps, _, _ = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        bar_timeframe="10m",
    )
    atr_step = next(s for s in steps if s.key == "atr_expansion")
    exposure_step = next(s for s in steps if s.key == "exposure_and_limits")
    assert "10m" in atr_step.detail
    assert "10m" in exposure_step.detail


def test_choch_gate_is_absent_when_disabled():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    highs, lows, closes = _flat_ohlc()
    params = Version1TradingParams()
    strategy = StrategyParams(
        sandbox_mode=True,
        sandbox_skip_atr_expansion=True,
        require_bos_entry=False,
        require_choch_entry=False,
    )

    steps, _, _ = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        strategy_params=strategy,
    )

    assert not any(step.key == "choch_gate" for step in steps)


def test_choch_gate_passes_after_bearish_break_and_bullish_reclaim():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    highs = [100.5] * 20 + [100.0, 99.2, 100.1, 100.3, 100.4, 100.2, 100.3, 100.4, 100.5, 101.8]
    lows = [99.5] * 20 + [97.5, 98.0, 98.9, 99.1, 99.3, 99.4, 99.6, 99.7, 99.8, 100.8]
    closes = [100.0] * 20 + [98.0, 98.7, 99.5, 99.8, 100.0, 100.1, 100.2, 100.3, 100.4, 101.4]
    params = Version1TradingParams()
    strategy = StrategyParams(
        sandbox_mode=True,
        sandbox_skip_atr_expansion=True,
        require_bos_entry=False,
        require_choch_entry=True,
        choch_swing_lookback=6,
        choch_reversal_lookback=12,
        choch_distance_atr=0.0,
    )

    steps, _, side = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        strategy_params=strategy,
    )

    choch_step = next(step for step in steps if step.key == "choch_gate")
    assert side == "LONG"
    assert choch_step.passed is True
    assert "bullish CHOCH" in choch_step.detail


def test_choch_reversal_mode_skips_strong_trend_continuation():
    decision = RegimeDecision(
        tier="TIER_1",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    highs, lows, closes = _flat_ohlc()
    params = Version1TradingParams()
    strategy = StrategyParams(
        sandbox_mode=True,
        sandbox_skip_atr_expansion=True,
        require_bos_entry=False,
        require_choch_entry=True,
        choch_reversal_mode=True,
    )
    market_day = MarketDayClassification(
        day_type="STRONG_TREND",
        block_directional=False,
        allow_mean_reversion=False,
        risk_size_multiplier=1.0,
        detail="strong trend test",
    )

    steps, _, side = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        strategy_params=strategy,
        market_day=market_day,
    )

    choch_step = next(step for step in steps if step.key == "choch_gate")
    assert side == "LONG"
    assert choch_step.passed is True
    assert choch_step.detail == "skipped_strong_trend_reversal_mode"


def test_choch_reversal_mode_still_checks_weak_trend_context():
    decision = RegimeDecision(
        tier="TIER_2",
        macro_direction="BULLISH",
        confirmation_passed=True,
        details={},
    )
    highs, lows, closes = _flat_ohlc()
    params = Version1TradingParams()
    strategy = StrategyParams(
        sandbox_mode=True,
        sandbox_skip_atr_expansion=True,
        require_bos_entry=False,
        require_choch_entry=True,
        choch_reversal_mode=True,
    )
    market_day = MarketDayClassification(
        day_type="WEAK_TREND",
        block_directional=False,
        allow_mean_reversion=False,
        risk_size_multiplier=1.0,
        detail="weak trend test",
    )

    steps, _, side = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
        strategy_params=strategy,
        market_day=market_day,
    )

    choch_step = next(step for step in steps if step.key == "choch_gate")
    assert side == "LONG"
    assert choch_step.passed is False
    assert "no recent bearish structure break" in choch_step.detail


def test_mean_reversion_long_at_lower_band():
    closes = [100.0] * 19 + [98.0]
    params = StrategyParams(
        mean_reversion_bb_period=20,
        mean_reversion_rsi_period=14,
        mean_reversion_rsi_oversold=35.0,
    )
    signal = evaluate_mean_reversion_signal(closes, params=params)
    assert signal.passed is True
    assert signal.side == "LONG"


def test_exit_requires_two_bar_tenkan_break():
    params = Version1TradingParams()
    n = 30
    closes = [100.5] * (n - 2) + [99.0, 98.5]
    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=100.0,
        current_stop_price=95.0,
        target_price=110.0,
        risk_per_unit=5.0,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 15, tzinfo=timezone.utc),
        bar_high=100.0,
        bar_low=98.0,
        bar_close=98.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=closes,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(structure_exit_confirm_bars=2, structure_exit_atr_buffer=0.0),
    )
    assert ex.should_exit is True
    assert ex.reason == "momentum_failure_tenkan"


def test_exit_single_bar_tenkan_break_does_not_exit_with_confirmation():
    params = Version1TradingParams()
    n = 30
    closes = [100.5] * (n - 1) + [98.5]
    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=100.0,
        current_stop_price=95.0,
        target_price=110.0,
        risk_per_unit=5.0,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 10, tzinfo=timezone.utc),
        bar_high=100.0,
        bar_low=98.0,
        bar_close=98.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=closes,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(structure_exit_confirm_bars=2),
    )
    assert ex.should_exit is False


def test_tenkan_exit_only_when_losing_does_not_cut_profitable_trade():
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
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 20, tzinfo=timezone.utc),
        bar_high=101.5,
        bar_low=100.8,
        bar_close=101.0,
        highs_5m=[103.0] * n,
        lows_5m=[101.0] * n,
        closes_5m=[101.0] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(
            structure_exit_confirm_bars=2,
            structure_exit_atr_buffer=0.0,
            tenkan_exit_only_when_losing=True,
            theta_flat_exit_minutes=60,
        ),
    )
    assert ex.should_exit is False
    assert ex.reason == "hold"


def test_min_bars_before_structure_exit_delays_tenkan_exit():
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
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 10, tzinfo=timezone.utc),
        bar_high=100.0,
        bar_low=98.0,
        bar_close=98.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=[98.5] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(
            structure_exit_confirm_bars=2,
            structure_exit_atr_buffer=0.0,
            min_bars_before_structure_exit=3,
        ),
    )
    assert ex.should_exit is False
    assert ex.reason == "hold"


def test_theta_flat_stagnation_exit():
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
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 25, tzinfo=timezone.utc),
        bar_high=100.2,
        bar_low=99.8,
        bar_close=100.1,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=[100.1] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(theta_flat_exit_minutes=20, theta_flat_exit_max_r=0.3),
    )
    assert ex.should_exit is True
    assert ex.reason == "theta_flat_stagnation"


def test_theta_flat_only_when_losing_does_not_cut_small_winner():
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
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 25, tzinfo=timezone.utc),
        bar_high=100.2,
        bar_low=99.8,
        bar_close=100.1,
        highs_5m=[100.3] * n,
        lows_5m=[99.8] * n,
        closes_5m=[100.1] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(
            theta_flat_exit_minutes=20,
            theta_flat_exit_max_r=0.3,
            theta_flat_only_when_losing=True,
        ),
    )
    assert ex.should_exit is False
    assert ex.reason == "hold"


def test_rsi_and_bollinger_helpers():
    closes = [float(100 + (i % 5) - 2) for i in range(30)]
    lower, mid, upper = bollinger_bands(closes, period=20, std_dev=2.0)
    assert lower < mid < upper
    value = rsi(closes, period=14)
    assert 0.0 <= value <= 100.0
