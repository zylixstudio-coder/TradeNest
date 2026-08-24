"""Version 1 §6–§10 exits on closed 5m bars (stop, target, Tier 1 BOS/Kijun, momentum, time, EOD)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .strategy_params import StrategyParams
from .time_sessions import end_of_session_exit_reason, past_session_end
from .version1_spec import Version1TradingParams


@dataclass(frozen=True)
class ExitDecision:
    should_exit: bool
    reason: str
    new_stop_price: float | None = None
    trailing_armed: bool | None = None


def _tenkan_mid(highs: list[float], lows: list[float]) -> float | None:
    if len(highs) < 9 or len(lows) < 9:
        return None
    i = len(highs) - 1
    return (max(highs[i - 8 : i + 1]) + min(lows[i - 8 : i + 1])) / 2


def _kijun_mid(highs: list[float], lows: list[float]) -> float | None:
    if len(highs) < 26 or len(lows) < 26:
        return None
    i = len(highs) - 1
    return (max(highs[i - 25 : i + 1]) + min(lows[i - 25 : i + 1])) / 2


def _bars_since_entry_5m(entry_time_utc: datetime, now_utc: datetime) -> int:
    return max(0, int((now_utc - entry_time_utc).total_seconds() // 300))


def _minutes_open(entry_time_utc: datetime, now_utc: datetime) -> float:
    return (now_utc - entry_time_utc).total_seconds() / 60.0


def _opposite_bos_long(lows_5m: list[float], close_now: float, atr_now: float, params: Version1TradingParams) -> bool:
    lb = max(3, params.bos_swing_lookback)
    if len(lows_5m) <= lb + 1 or atr_now <= 0:
        return False
    swing_low = min(lows_5m[-(lb + 1) : -1])
    if close_now >= swing_low:
        return False
    dist = swing_low - close_now
    return dist >= params.break_distance_atr * atr_now


def _opposite_bos_short(highs_5m: list[float], close_now: float, atr_now: float, params: Version1TradingParams) -> bool:
    lb = max(3, params.bos_swing_lookback)
    if len(highs_5m) <= lb + 1 or atr_now <= 0:
        return False
    swing_high = max(highs_5m[-(lb + 1) : -1])
    if close_now <= swing_high:
        return False
    dist = close_now - swing_high
    return dist >= params.break_distance_atr * atr_now


def _consecutive_closes_against_level(
    *,
    side: str,
    closes: list[float],
    level: float,
    atr_now: float,
    confirm_bars: int,
    atr_buffer: float,
) -> bool:
    if confirm_bars <= 0 or len(closes) < confirm_bars or atr_now <= 0:
        return False
    buffer = atr_buffer * atr_now
    recent = closes[-confirm_bars:]
    if side == "LONG":
        return all(c < level - buffer for c in recent)
    return all(c > level + buffer for c in recent)


def _target_exit_reason(entry_price: float, target_price: float, risk_per_unit: float) -> str:
    if risk_per_unit <= 0:
        return "target_hit"
    r_multiple = abs(float(target_price) - float(entry_price)) / float(risk_per_unit)
    pretty = f"{r_multiple:.4f}".rstrip("0").rstrip(".").replace(".", "_")
    return f"target_{pretty}R"


def evaluate_exit_version1(
    *,
    side: str,
    tier_at_entry: str,
    entry_price: float,
    current_stop_price: float,
    target_price: float,
    risk_per_unit: float,
    trailing_armed: bool,
    entry_time_utc: datetime,
    now_utc: datetime,
    bar_high: float,
    bar_low: float,
    bar_close: float,
    highs_5m: list[float],
    lows_5m: list[float],
    closes_5m: list[float],
    atr_5m: float,
    params: Version1TradingParams,
    app_timezone: str,
    tier3_time_stop_minutes: int = 22,
    universal_wait_minutes: int = 120,
    universal_min_r: float = 0.5,
    min_bars_before_structure_exit: int = 1,
    enforce_end_of_session_exit: bool = True,
    session_market: str = "NSE",
    strategy_params: StrategyParams | None = None,
) -> ExitDecision:
    """
    §10 priority: stop → target → (Tier 1: opposite BOS, Kijun break) → momentum failure →
    Tier 3 time → universal time+R → EOD. Tier 1 Kijun trail lifts stop without exiting.
    """
    strategy = strategy_params or StrategyParams()
    confirm_bars = max(1, strategy.structure_exit_confirm_bars)
    atr_buffer = strategy.structure_exit_atr_buffer
    min_structure_bars = max(
        int(min_bars_before_structure_exit),
        int(getattr(strategy, "min_bars_before_structure_exit", 1)),
    )

    if len(closes_5m) != len(highs_5m) or len(closes_5m) != len(lows_5m):
        return ExitDecision(True, "invalid_ohlc_series")

    if risk_per_unit <= 0:
        return ExitDecision(True, "invalid_risk_per_unit")

    if side == "LONG":
        pnl_r = (bar_close - entry_price) / risk_per_unit
    else:
        pnl_r = (entry_price - bar_close) / risk_per_unit

    kij = _kijun_mid(highs_5m, lows_5m)
    trail_active = trailing_armed or (tier_at_entry == "TIER_1" and pnl_r >= 1.0)
    effective_stop = current_stop_price
    if tier_at_entry == "TIER_1" and trail_active and kij is not None:
        if side == "LONG":
            effective_stop = max(current_stop_price, kij)
        else:
            effective_stop = min(current_stop_price, kij)

    if side == "LONG":
        if bar_low <= effective_stop:
            return ExitDecision(True, "stop_hit")
        if bar_high >= target_price:
            return ExitDecision(True, _target_exit_reason(entry_price, target_price, risk_per_unit))
    else:
        if bar_high >= effective_stop:
            return ExitDecision(True, "stop_hit")
        if bar_low <= target_price:
            return ExitDecision(True, _target_exit_reason(entry_price, target_price, risk_per_unit))

    bars_since = _bars_since_entry_5m(entry_time_utc, now_utc)
    atr_now = float(atr_5m)
    tenkan = _tenkan_mid(highs_5m, lows_5m)

    if tier_at_entry == "TIER_1" and bars_since >= min_structure_bars:
        if side == "LONG" and _opposite_bos_long(lows_5m, bar_close, atr_now, params):
            return ExitDecision(True, "tier1_opposite_bos")
        if side == "SHORT" and _opposite_bos_short(highs_5m, bar_close, atr_now, params):
            return ExitDecision(True, "tier1_opposite_bos")

        if kij is not None:
            if side == "LONG" and _consecutive_closes_against_level(
                side="LONG",
                closes=closes_5m,
                level=kij,
                atr_now=atr_now,
                confirm_bars=confirm_bars,
                atr_buffer=atr_buffer,
            ):
                return ExitDecision(True, "tier1_kijun_break")
            if side == "SHORT" and _consecutive_closes_against_level(
                side="SHORT",
                closes=closes_5m,
                level=kij,
                atr_now=atr_now,
                confirm_bars=confirm_bars,
                atr_buffer=atr_buffer,
            ):
                return ExitDecision(True, "tier1_kijun_break")

    tenkan_exit_allowed = not strategy.tenkan_exit_only_when_losing or pnl_r < 0
    if bars_since >= min_structure_bars and tenkan is not None and tenkan_exit_allowed:
        if side == "LONG" and _consecutive_closes_against_level(
            side="LONG",
            closes=closes_5m,
            level=tenkan,
            atr_now=atr_now,
            confirm_bars=confirm_bars,
            atr_buffer=atr_buffer,
        ):
            return ExitDecision(True, "momentum_failure_tenkan")
        if side == "SHORT" and _consecutive_closes_against_level(
            side="SHORT",
            closes=closes_5m,
            level=tenkan,
            atr_now=atr_now,
            confirm_bars=confirm_bars,
            atr_buffer=atr_buffer,
        ):
            return ExitDecision(True, "momentum_failure_tenkan")

    mins = _minutes_open(entry_time_utc, now_utc)

    if (
        mins >= strategy.theta_flat_exit_minutes
        and abs(pnl_r) < strategy.theta_flat_exit_max_r
        and (not strategy.theta_flat_only_when_losing or pnl_r < 0)
    ):
        return ExitDecision(True, "theta_flat_stagnation")

    if tier_at_entry == "TIER_3" and mins >= tier3_time_stop_minutes:
        return ExitDecision(True, "tier3_time_stop")

    if mins >= universal_wait_minutes and pnl_r < universal_min_r:
        return ExitDecision(True, "universal_under_half_R_after_2h")

    if enforce_end_of_session_exit and past_session_end(now_utc, app_timezone, market=session_market):
        return ExitDecision(True, end_of_session_exit_reason(session_market))

    if tier_at_entry == "TIER_1" and effective_stop != current_stop_price:
        return ExitDecision(
            False,
            "tier1_trailing_lift",
            new_stop_price=effective_stop,
            trailing_armed=trail_active,
        )

    if tier_at_entry == "TIER_1":
        return ExitDecision(False, "hold", trailing_armed=trail_active)

    return ExitDecision(False, "hold")
