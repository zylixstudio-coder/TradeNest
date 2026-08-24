"""
Milestone 2 entry stack (files/milestones.txt), aligned to Version 1 section 4.

Evaluates checks in documentation order; all must pass for a signal. Does not place orders.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from zoneinfo import ZoneInfo

from ..indicators import atr, atr_expansion_vs_recent_mean
from ..regime_engine import RegimeDecision
from .market_day_classifier import MarketDayClassification
from .risk_stack import effective_max_trades_per_day
from .strategy_params import StrategyParams
from .time_sessions import session_allowed, time_risk_multiplier
from .version1_spec import Version1TradingParams


@dataclass(frozen=True)
class StackStep:
    key: str
    passed: bool
    detail: str


def apply_sandbox_trading_params(
    params: Version1TradingParams, strategy: StrategyParams
) -> Version1TradingParams:
    if not strategy.sandbox_mode:
        return params
    return replace(
        params,
        atr_period=strategy.sandbox_atr_period,
        atr_mean_window=strategy.sandbox_atr_mean_window,
    )


def _atr_now(
    highs: list[float], lows: list[float], closes: list[float], period: int
) -> float:
    return atr(highs, lows, closes, period=period)


def _late_session_theta_allowed(
    now_utc: datetime,
    app_timezone: str,
    highs: list[float],
    lows: list[float],
    closes: list[float],
    atr_now: float,
    strategy: StrategyParams | None,
    atr_period: int,
) -> tuple[bool, str]:
    if strategy is None:
        return True, "theta_gate_disabled"
    local = now_utc.astimezone(ZoneInfo(app_timezone))
    cutoff = local.replace(
        hour=strategy.late_session_cutoff_hour,
        minute=strategy.late_session_cutoff_minute,
        second=0,
        microsecond=0,
    )
    if local < cutoff:
        return True, "before_late_session_cutoff"

    session_atrs: list[float] = []
    if len(closes) >= atr_period + 2:
        for end in range(atr_period + 1, len(closes) + 1):
            try:
                session_atrs.append(
                    _atr_now(highs[:end], lows[:end], closes[:end], atr_period)
                )
            except ValueError:
                continue
    if not session_atrs:
        return False, "late_session_insufficient_atr_history"

    daily_mean_atr = sum(session_atrs) / len(session_atrs)
    if atr_now >= daily_mean_atr:
        return True, f"late_session_atr_ok atr={atr_now:.4f}>=mean={daily_mean_atr:.4f}"
    return False, f"late_session_low_atr atr={atr_now:.4f}<mean={daily_mean_atr:.4f}"


def _bos_entry_allowed(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    atr_now: float,
    proposed_side: str | None,
    params: Version1TradingParams,
) -> tuple[bool, str]:
    if proposed_side not in ("LONG", "SHORT"):
        return False, "no_proposed_side_for_bos"

    bos_lookback = max(3, params.bos_swing_lookback)
    barrier_lookback = max(bos_lookback, params.barrier_swing_lookback)
    min_needed = barrier_lookback + 1
    if len(highs) < min_needed or len(lows) < min_needed or len(closes) < min_needed:
        return False, f"need >={min_needed} closed bars for BOS, have {len(closes)}"

    bos_window_high = max(highs[-(bos_lookback + 1) : -1])
    bos_window_low = min(lows[-(bos_lookback + 1) : -1])
    barrier_window_high = max(highs[-(barrier_lookback + 1) : -1])
    barrier_window_low = min(lows[-(barrier_lookback + 1) : -1])
    close_px = closes[-1]
    break_buffer = params.break_distance_atr * atr_now
    barrier_buffer = params.barrier_distance_atr * atr_now

    if proposed_side == "LONG":
        bos_level = bos_window_high + break_buffer
        barrier_level = barrier_window_high + barrier_buffer
        if close_px <= bos_level:
            return (
                False,
                f"close={close_px:.2f} not above BOS level {bos_level:.2f} "
                f"(swing_high={bos_window_high:.2f}, break={break_buffer:.2f})",
            )
        if close_px <= barrier_level:
            return (
                False,
                f"close={close_px:.2f} too near resistance {barrier_level:.2f} "
                f"(barrier_high={barrier_window_high:.2f}, buffer={barrier_buffer:.2f})",
            )
        return (
            True,
            f"close={close_px:.2f} broke above swing_high={bos_window_high:.2f} "
            f"and cleared resistance={barrier_window_high:.2f} "
            f"(break={break_buffer:.2f}, barrier={barrier_buffer:.2f})",
        )

    bos_level = bos_window_low - break_buffer
    barrier_level = barrier_window_low - barrier_buffer
    if close_px >= bos_level:
        return (
            False,
            f"close={close_px:.2f} not below BOS level {bos_level:.2f} "
            f"(swing_low={bos_window_low:.2f}, break={break_buffer:.2f})",
        )
    if close_px >= barrier_level:
        return (
            False,
            f"close={close_px:.2f} too near support {barrier_level:.2f} "
            f"(barrier_low={barrier_window_low:.2f}, buffer={barrier_buffer:.2f})",
        )
    return (
        True,
        f"close={close_px:.2f} broke below swing_low={bos_window_low:.2f} "
        f"and cleared support={barrier_window_low:.2f} "
        f"(break={break_buffer:.2f}, barrier={barrier_buffer:.2f})",
    )


def choch_entry_allowed(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    atr_now: float,
    proposed_side: str | None,
    strategy: StrategyParams,
) -> tuple[bool, str]:
    if proposed_side not in ("LONG", "SHORT"):
        return False, "no_proposed_side_for_choch"

    swing_lookback = max(3, int(strategy.choch_swing_lookback))
    reversal_lookback = max(swing_lookback + 1, int(strategy.choch_reversal_lookback))
    min_needed = reversal_lookback + swing_lookback + 1
    if len(highs) < min_needed or len(lows) < min_needed or len(closes) < min_needed:
        return False, f"need >={min_needed} closed bars for CHOCH, have {len(closes)}"

    buffer = max(0.0, float(strategy.choch_distance_atr)) * atr_now
    current_close = closes[-1]
    current_swing_high = max(highs[-(swing_lookback + 1) : -1])
    current_swing_low = min(lows[-(swing_lookback + 1) : -1])

    start_idx = len(closes) - reversal_lookback - 1
    end_idx = len(closes) - 1
    opposite_break_found = False
    opposite_break_level = None

    for idx in range(max(swing_lookback, start_idx), end_idx):
        prior_high = max(highs[idx - swing_lookback : idx])
        prior_low = min(lows[idx - swing_lookback : idx])
        if proposed_side == "LONG" and closes[idx] < prior_low - buffer:
            opposite_break_found = True
            opposite_break_level = prior_low
        elif proposed_side == "SHORT" and closes[idx] > prior_high + buffer:
            opposite_break_found = True
            opposite_break_level = prior_high

    if not opposite_break_found:
        direction = "bearish" if proposed_side == "LONG" else "bullish"
        return False, f"no recent {direction} structure break for CHOCH"

    if proposed_side == "LONG":
        choch_level = current_swing_high + buffer
        if current_close <= choch_level:
            return (
                False,
                f"close={current_close:.2f} not above CHOCH level {choch_level:.2f} "
                f"(swing_high={current_swing_high:.2f}, break={buffer:.2f}, prior_break={opposite_break_level:.2f})",
            )
        return (
            True,
            f"bullish CHOCH: prior bearish break near {opposite_break_level:.2f}, "
            f"close={current_close:.2f} reclaimed swing_high={current_swing_high:.2f} "
            f"(break={buffer:.2f})",
        )

    choch_level = current_swing_low - buffer
    if current_close >= choch_level:
        return (
            False,
            f"close={current_close:.2f} not below CHOCH level {choch_level:.2f} "
            f"(swing_low={current_swing_low:.2f}, break={buffer:.2f}, prior_break={opposite_break_level:.2f})",
        )
    return (
        True,
        f"bearish CHOCH: prior bullish break near {opposite_break_level:.2f}, "
        f"close={current_close:.2f} lost swing_low={current_swing_low:.2f} "
        f"(break={buffer:.2f})",
    )


def _choch_reversal_context(market_day: MarketDayClassification | None) -> bool:
    if market_day is None:
        return True
    return market_day.day_type != "STRONG_TREND"


def evaluate_six_condition_stack(
    decision: RegimeDecision,
    highs_5m: list[float],
    lows_5m: list[float],
    closes_5m: list[float],
    now_utc: datetime,
    app_timezone: str,
    params: Version1TradingParams,
    *,
    trades_today: int,
    open_trades: int,
    portfolio_exposure_pct: float,
    day_pnl_pct: float,
    consecutive_red_days: int,
    loss_trades_today: int,
    max_trades_per_day_config: int,
    allow_outside_session: bool = False,
    session_market: str = "NSE",
    strategy_params: StrategyParams | None = None,
    market_day: MarketDayClassification | None = None,
    momentum_only: bool = True,
    apply_bos_gate: bool = True,
    bar_timeframe: str = "5m",
) -> tuple[list[StackStep], float | None, str | None]:
    """
    Returns (steps, atr_now or None, proposed_side LONG|SHORT or None).

    When momentum_only=False, regime alignment is skipped (mean-reversion path).
    """
    steps: list[StackStep] = []
    strategy = strategy_params or StrategyParams()
    effective_params = apply_sandbox_trading_params(params, strategy)

    if momentum_only and market_day is not None:
        skip_range = strategy.sandbox_mode and strategy.sandbox_skip_range_block
        if market_day.day_type == "EVENT_RISK":
            steps.append(
                StackStep(
                    key="market_day_classifier",
                    passed=False,
                    detail=market_day.detail,
                )
            )
            return steps, None, None
        if market_day.block_directional and not skip_range:
            steps.append(
                StackStep(
                    key="market_day_classifier",
                    passed=False,
                    detail=f"block_directional {market_day.day_type}: {market_day.detail}",
                )
            )
            return steps, None, None
        steps.append(
            StackStep(
                key="market_day_classifier",
                passed=True,
                detail=f"{market_day.day_type}: {market_day.detail}",
            )
        )

    # 1) Regime alignment (macro + tier + confirmation + proposed side)
    allow_tier3 = strategy.sandbox_mode and strategy.sandbox_allow_tier3
    allowed_tiers = ("TIER_1", "TIER_2") + (("TIER_3",) if allow_tier3 else ())

    ok_regime = False
    proposed_side: str | None = None
    if momentum_only:
        ok_regime = (
            decision.tier in allowed_tiers
            and decision.confirmation_passed
            and decision.macro_direction in ("BULLISH", "BEARISH")
        )
        if market_day is not None and market_day.day_type == "WEAK_TREND":
            ok_regime = ok_regime and decision.tier == "TIER_2"
        if ok_regime:
            proposed_side = "LONG" if decision.macro_direction == "BULLISH" else "SHORT"
    else:
        ok_regime = True
        steps.append(
            StackStep(
                key="regime_alignment",
                passed=True,
                detail="skipped_mean_reversion_path",
            )
        )

    if momentum_only:
        steps.append(
            StackStep(
                key="regime_alignment",
                passed=ok_regime,
                detail="tier in {T1,T2"
                + (",T3}" if allow_tier3 else "}")
                + ", confirmation ok, macro bullish/bearish"
                if ok_regime
                else f"tier={decision.tier}, confirm={decision.confirmation_passed}, macro={decision.macro_direction}",
            )
        )

    ok_sess, sess_reason = session_allowed(
        now_utc,
        app_timezone,
        market=session_market,
        allow_outside_session=allow_outside_session,
    )
    t_mult, band_name = time_risk_multiplier(
        now_utc,
        app_timezone,
        market=session_market,
        allow_outside_session=allow_outside_session,
    )
    ok_time = ok_sess and t_mult > 0
    steps.append(
        StackStep(
            key="time_session_and_multiplier",
            passed=ok_time,
            detail=f"{sess_reason}, band={band_name}, mult={t_mult}" if ok_time else sess_reason,
        )
    )

    min_len = effective_params.atr_period + effective_params.atr_mean_window
    if len(closes_5m) < min_len:
        steps.append(
            StackStep(
                key="atr_expansion",
                passed=False,
                detail=f"need >={min_len} closed {bar_timeframe} bars, have {len(closes_5m)}",
            )
        )
        steps.append(
            StackStep(
                key="bos_gate",
                passed=False,
                detail="short_circuit_insufficient_entry_history",
            )
        )
        steps.append(
            StackStep(
                key="exposure_and_limits",
                passed=False,
                detail=f"short_circuit_insufficient_entry_tf_{bar_timeframe}",
            )
        )
        return steps, None, proposed_side

    atr_now = _atr_now(highs_5m, lows_5m, closes_5m, effective_params.atr_period)

    skip_atr_exp = strategy.sandbox_mode and strategy.sandbox_skip_atr_expansion
    if skip_atr_exp:
        ok_exp = True
        cur_atr = atr_now
        base_atr = atr_now
        exp_detail = "sandbox_skip_atr_expansion"
    else:
        ok_exp, cur_atr, base_atr, _ = atr_expansion_vs_recent_mean(
            highs_5m,
            lows_5m,
            closes_5m,
            period=effective_params.atr_period,
            mean_window=effective_params.atr_mean_window,
        )
        exp_detail = f"atr_now={cur_atr:.4f} vs mean_prior={base_atr:.4f}"

    steps.append(
        StackStep(
            key="atr_expansion",
            passed=ok_exp,
            detail=exp_detail,
        )
    )

    if apply_bos_gate:
        bos_ok, bos_detail = _bos_entry_allowed(
            highs_5m,
            lows_5m,
            closes_5m,
            atr_now,
            proposed_side,
            effective_params,
        )
    else:
        bos_ok, bos_detail = True, "skipped_mean_reversion_path"

    steps.append(
        StackStep(
            key="bos_gate",
            passed=bos_ok,
            detail=bos_detail,
        )
    )

    if strategy.require_choch_entry and momentum_only:
        if strategy.choch_reversal_mode and not _choch_reversal_context(market_day):
            choch_ok = True
            choch_detail = "skipped_strong_trend_reversal_mode"
        else:
            choch_ok, choch_detail = choch_entry_allowed(
                highs_5m,
                lows_5m,
                closes_5m,
                atr_now,
                proposed_side,
                strategy,
            )
        steps.append(
            StackStep(
                key="choch_gate",
                passed=choch_ok,
                detail=choch_detail,
            )
        )

    theta_ok, theta_detail = _late_session_theta_allowed(
        now_utc,
        app_timezone,
        highs_5m,
        lows_5m,
        closes_5m,
        atr_now,
        strategy,
        effective_params.atr_period,
    )
    steps.append(
        StackStep(
            key="theta_late_session_gate",
            passed=theta_ok,
            detail=theta_detail,
        )
    )

    max_day = effective_max_trades_per_day(
        consecutive_red_days, max_trades_per_day_config, effective_params
    )
    ok_cap = True
    reasons: list[str] = []
    if portfolio_exposure_pct >= effective_params.max_exposure_pct:
        ok_cap = False
        reasons.append(
            f"exposure {portfolio_exposure_pct:.4f}>={effective_params.max_exposure_pct:.4f}"
        )
    if trades_today >= max_day:
        ok_cap = False
        reasons.append(f"trades_today {trades_today}>={max_day}")
    if open_trades >= effective_params.max_open_trades:
        ok_cap = False
        reasons.append(f"open_trades {open_trades}>={effective_params.max_open_trades}")
    if day_pnl_pct <= -effective_params.daily_loss_cap_pct + 1e-12:
        ok_cap = False
        reasons.append(f"daily_pnl_pct {day_pnl_pct:.4f} hits loss cap")
    if loss_trades_today >= effective_params.max_loss_trades_per_day:
        ok_cap = False
        reasons.append(
            f"loss_trades_today {loss_trades_today}>={effective_params.max_loss_trades_per_day} (section 7 stop trading)"
        )

    steps.append(
        StackStep(
            key="exposure_and_limits",
            passed=ok_cap,
            detail="; ".join(reasons) if reasons else "within exposure/trade/loss limits",
        )
    )

    return steps, atr_now, proposed_side
