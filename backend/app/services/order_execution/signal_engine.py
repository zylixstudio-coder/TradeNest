"""Trade signal evaluation: risk stack × six-condition entry × trade plan × Greeks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

from ..indicators import atr, vwap
from ..regime_engine import RegimeDecision
from .entry_stack import StackStep, apply_sandbox_trading_params, choch_entry_allowed, evaluate_six_condition_stack
from .greeks_gate import GreeksThresholds, evaluate_greeks_gate
from .market_day_classifier import (
    MarketDayClassification,
    classify_market_day,
    is_confirmed_trend_regime,
)
from .fifteen_min_filter import evaluate_15m_alignment_step
from .mean_reversion import evaluate_mean_reversion_signal
from .risk_stack import daily_risk_multiplier, effective_risk_fraction
from .stop_caps import max_stop_atr_for_tier
from ...timeframe_policy import resolve_timeframe_policy
from .strategy_params import StrategyParams
from .trade_plan import build_trade_plan
from .time_sessions import market_from_app_config, time_risk_multiplier
from .version1_spec import Version1TradingParams


def _config_bool(cfg: dict, key: str, default: bool = False) -> bool:
    raw = cfg.get(key, default)
    if isinstance(raw, bool):
        return raw
    return str(raw).lower() == "true"


def _current_session_vwap_inputs(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
    open_times: list[datetime],
    app_timezone: str,
) -> tuple[list[float], list[float], list[float], list[float]]:
    if not open_times or not (len(highs) == len(lows) == len(closes) == len(volumes) == len(open_times)):
        return highs, lows, closes, volumes
    tz = ZoneInfo(app_timezone)
    current_day = open_times[-1].astimezone(tz).date()
    start = 0
    for idx, open_time in enumerate(open_times):
        if open_time.astimezone(tz).date() == current_day:
            start = idx
            break
    return highs[start:], lows[start:], closes[start:], volumes[start:]


OptionGreeksFetchResult = tuple[dict[str, float] | None, str | None]


@dataclass(frozen=True)
class TradeSignalEvaluation:
    """Signal evaluation; broker execution is orchestrator-owned."""

    all_passed: bool
    steps: list[dict[str, Any]]
    proposed_side: str | None
    atr_5m: float | None
    atr_entry: float | None
    entry_timeframe: str
    time_risk_multiplier: float
    time_band: str
    daily_risk_multiplier: float
    effective_risk_fraction: float | None
    max_stop_atr_cap: float | None
    trade_plan: dict[str, Any] | None
    selected_option_tradingsymbol: str | None
    note: str
    strategy_mode: str | None = None
    market_day_type: str | None = None
    entry_tier: str | None = None


def evaluate_trade_signal(
    decision: RegimeDecision,
    highs_5m: list[float],
    lows_5m: list[float],
    closes_5m: list[float],
    now_utc: datetime,
    app_timezone: str,
    app_config: dict[str, Any],
    *,
    trades_today: int = 0,
    open_trades: int = 0,
    portfolio_exposure_pct: float = 0.0,
    day_pnl_pct: float = 0.0,
    consecutive_red_days: int = 0,
    loss_trades_today: int = 0,
    option_greeks: dict[str, float] | None = None,
    fetch_option_greeks: Callable[[str], OptionGreeksFetchResult] | None = None,
    open_times_5m: list[datetime] | None = None,
    hourly_highs: list[float] | None = None,
    hourly_lows: list[float] | None = None,
    hourly_open_times: list[datetime] | None = None,
    closes_15m: list[float] | None = None,
    entry_highs: list[float] | None = None,
    entry_lows: list[float] | None = None,
    entry_closes: list[float] | None = None,
    entry_volumes: list[float] | None = None,
    entry_open_times: list[datetime] | None = None,
    entry_timeframe: str = "5m",
) -> TradeSignalEvaluation:
    params = Version1TradingParams.from_app_config(app_config)
    strategy = StrategyParams.from_app_config(app_config)
    tf_policy = resolve_timeframe_policy(app_config)
    effective_params = apply_sandbox_trading_params(params, strategy)
    entry_highs = entry_highs or highs_5m
    entry_lows = entry_lows or lows_5m
    entry_closes = entry_closes or closes_5m
    entry_volumes = entry_volumes or []
    entry_open_times = entry_open_times or open_times_5m or []
    max_trades_day = int(app_config.get("MAX_TRADES_PER_DAY", 3))
    allow_outside_session = _config_bool(app_config, "V1_ALLOW_OUTSIDE_SESSION", False)
    session_market = market_from_app_config(app_config)
    market_atr_5m: float | None = None
    if len(highs_5m) >= effective_params.atr_period + 1:
        market_atr_5m = atr(highs_5m, lows_5m, closes_5m, period=effective_params.atr_period)
    entry_atr: float | None = None
    if len(entry_highs) >= effective_params.atr_period + 1:
        entry_atr = atr(entry_highs, entry_lows, entry_closes, period=effective_params.atr_period)

    market_day: MarketDayClassification | None = None
    if strategy.market_day_classifier_enabled:
        market_day = classify_market_day(
            decision=decision,
            highs_5m=highs_5m,
            lows_5m=lows_5m,
            open_times_5m=open_times_5m or [],
            hourly_highs=hourly_highs or [],
            hourly_lows=hourly_lows or [],
            hourly_open_times=hourly_open_times or [],
            now_utc=now_utc,
            app_timezone=app_timezone,
            params=strategy,
        )

    strategy_mode = "momentum"
    trade_tier = decision.tier
    proposed_side: str | None = None
    raw_steps: list = []

    confirmed_trend = is_confirmed_trend_regime(decision)
    use_mean_reversion = (
        not confirmed_trend
        and market_day is not None
        and market_day.day_type == "RANGE"
        and market_day.allow_mean_reversion
        and strategy.mean_reversion_enabled
    )

    if use_mean_reversion:
        strategy_mode = "mean_reversion"
        trade_tier = "TIER_3"
        mr = evaluate_mean_reversion_signal(entry_closes, params=strategy)
        stack_steps, atr_now, momentum_side = evaluate_six_condition_stack(
            decision,
            entry_highs,
            entry_lows,
            entry_closes,
            now_utc,
            app_timezone,
            params,
            trades_today=trades_today,
            open_trades=open_trades,
            portfolio_exposure_pct=portfolio_exposure_pct,
            day_pnl_pct=day_pnl_pct,
            consecutive_red_days=consecutive_red_days,
            loss_trades_today=loss_trades_today,
            max_trades_per_day_config=max_trades_day,
            allow_outside_session=allow_outside_session,
            session_market=session_market,
            strategy_params=strategy,
            market_day=market_day,
            momentum_only=False,
            apply_bos_gate=False,
            bar_timeframe=entry_timeframe,
        )
        raw_steps = list(stack_steps)
        raw_steps.append(
            StackStep(
                key="mean_reversion_signal",
                passed=mr.passed,
                detail=mr.detail,
            )
        )
        proposed_side = mr.side if mr.passed else None
        if strategy.require_choch_entry and strategy.choch_reversal_mode:
            if atr_now is None:
                choch_ok = False
                choch_detail = "missing_atr_for_choch"
            else:
                choch_ok, choch_detail = choch_entry_allowed(
                    entry_highs,
                    entry_lows,
                    entry_closes,
                    float(atr_now),
                    proposed_side,
                    strategy,
                )
            raw_steps.append(StackStep(key="choch_gate", passed=choch_ok, detail=choch_detail))
    else:
        raw_steps, atr_now, proposed_side = evaluate_six_condition_stack(
            decision,
            entry_highs,
            entry_lows,
            entry_closes,
            now_utc,
            app_timezone,
            params,
            trades_today=trades_today,
            open_trades=open_trades,
            portfolio_exposure_pct=portfolio_exposure_pct,
            day_pnl_pct=day_pnl_pct,
            consecutive_red_days=consecutive_red_days,
            loss_trades_today=loss_trades_today,
            max_trades_per_day_config=max_trades_day,
            allow_outside_session=allow_outside_session,
            session_market=session_market,
            strategy_params=strategy,
            market_day=market_day,
            momentum_only=True,
            apply_bos_gate=strategy.require_bos_entry,
            bar_timeframe=entry_timeframe,
        )

    raw_steps.append(
        evaluate_15m_alignment_step(
            proposed_side,
            closes_15m or [],
            enabled=tf_policy.entry_15m_alignment_enabled(app_config),
        )
    )

    if strategy.require_vwap_entry:
        try:
            vwap_highs = entry_highs
            vwap_lows = entry_lows
            vwap_closes = entry_closes
            vwap_volumes = entry_volumes
            vwap_window = max(0, int(strategy.vwap_window))
            if vwap_window <= 0:
                vwap_highs, vwap_lows, vwap_closes, vwap_volumes = _current_session_vwap_inputs(
                    entry_highs,
                    entry_lows,
                    entry_closes,
                    entry_volumes,
                    entry_open_times,
                    app_timezone,
                )
            vwap_now = vwap(
                vwap_highs,
                vwap_lows,
                vwap_closes,
                vwap_volumes,
                window=vwap_window,
            )
            close_now = float(entry_closes[-1])
            if proposed_side == "LONG":
                vwap_ok = close_now >= vwap_now
                detail = f"close={close_now:.2f} {'>=' if vwap_ok else '<'} vwap={vwap_now:.2f}"
            elif proposed_side == "SHORT":
                vwap_ok = close_now <= vwap_now
                detail = f"close={close_now:.2f} {'<=' if vwap_ok else '>'} vwap={vwap_now:.2f}"
            else:
                vwap_ok = False
                detail = "no_proposed_side_for_vwap"
        except ValueError as e:
            vwap_ok = False
            detail = str(e)
        raw_steps.append(StackStep(key="vwap_entry", passed=vwap_ok, detail=detail))

    t_mult, band = time_risk_multiplier(
        now_utc,
        app_timezone,
        market=session_market,
        allow_outside_session=allow_outside_session,
    )
    d_mult = daily_risk_multiplier(consecutive_red_days, effective_params)

    eff: float | None = None
    cap: float | None = None
    if trade_tier in ("TIER_1", "TIER_2", "TIER_3"):
        eff = effective_risk_fraction(trade_tier, t_mult, consecutive_red_days, effective_params)
        cap = max_stop_atr_for_tier(trade_tier, effective_params)
        if market_day is not None and market_day.risk_size_multiplier < 1.0:
            eff *= market_day.risk_size_multiplier

    steps_payload: list[dict[str, Any]] = [
        {"key": s.key, "passed": s.passed, "detail": s.detail} for s in raw_steps
    ]
    if market_day is not None and not any(s["key"] == "market_day_classifier" for s in steps_payload):
        steps_payload.insert(
            0,
            {
                "key": "market_day_classifier",
                "passed": True,
                "detail": f"{market_day.day_type}: {market_day.detail}",
            },
        )
    steps_payload.insert(
        0,
        {
            "key": "strategy_mode",
            "passed": True,
            "detail": strategy_mode,
        },
    )
    all_passed = all(s.passed for s in raw_steps)

    trade_plan_dict: dict[str, Any] | None = None
    if all_passed and proposed_side and entry_atr is not None:
        try:
            entry_px = float(entry_closes[-1])
            plan = build_trade_plan(
                proposed_side,
                entry_px,
                entry_highs,
                entry_lows,
                float(entry_atr),
                trade_tier,
                effective_params,
            )
            trade_plan_dict = asdict(plan)
            trade_plan_dict["strategy_mode"] = strategy_mode
            steps_payload.append(
                {"key": "trade_plan", "passed": True, "detail": plan.stop_detail}
            )
        except ValueError as e:
            steps_payload.append({"key": "trade_plan", "passed": False, "detail": str(e)})
            all_passed = False
    elif all_passed:
        steps_payload.append(
            {
                "key": "trade_plan",
                "passed": False,
                "detail": "missing atr or proposed_side after stack",
            }
        )
        all_passed = False

    resolved_greeks = option_greeks
    sym_selected: str | None = None
    if resolved_greeks is None and fetch_option_greeks is not None and proposed_side:
        try:
            resolved_greeks, sym_selected = fetch_option_greeks(proposed_side, trade_tier)
        except TypeError:
            resolved_greeks, sym_selected = fetch_option_greeks(proposed_side)

    instrument_mode = str(app_config.get("TRADE_INSTRUMENT_MODE", "options") or "options").strip().lower()
    if instrument_mode == "futures":
        g_ok, g_detail = True, "greeks_not_applicable_futures"
    else:
        gthresh = GreeksThresholds.from_app_config(app_config)
        _skip = app_config.get("V1_GREEKS_SKIP_IF_MISSING", False)
        skip_missing = _skip if isinstance(_skip, bool) else str(_skip).lower() == "true"
        g_ok, g_detail = evaluate_greeks_gate(resolved_greeks, gthresh, skip_if_missing=skip_missing)
    steps_payload.append({"key": "greeks_filter", "passed": g_ok, "detail": g_detail})
    all_passed = all_passed and g_ok

    return TradeSignalEvaluation(
        all_passed=all_passed,
        steps=steps_payload,
        proposed_side=proposed_side,
        atr_5m=market_atr_5m,
        atr_entry=entry_atr,
        entry_timeframe=entry_timeframe,
        time_risk_multiplier=t_mult,
        time_band=band,
        daily_risk_multiplier=d_mult,
        effective_risk_fraction=eff,
        max_stop_atr_cap=cap,
        trade_plan=trade_plan_dict,
        selected_option_tradingsymbol=sym_selected,
        note=(
            f"Strategy mode={strategy_mode}; market_day="
            f"{market_day.day_type if market_day else 'disabled'}; "
            f"entry_tf={entry_timeframe}; "
            "Version 1 entry stack + optional mean reversion on range days."
        ),
        strategy_mode=strategy_mode,
        market_day_type=market_day.day_type if market_day else None,
        entry_tier=trade_tier,
    )
