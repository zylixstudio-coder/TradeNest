"""Intraday market-day classification: trend vs range vs event-risk (strategy doc §B1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..regime_engine import RegimeDecision
from .strategy_params import StrategyParams


def is_confirmed_trend_regime(decision: RegimeDecision) -> bool:
    """Tier 1/2 with enabled timeframe confirmation and a directional macro label."""
    tier = (decision.tier or "").upper()
    return (
        tier in ("TIER_1", "TIER_2")
        and decision.confirmation_passed
        and decision.macro_direction in ("BULLISH", "BEARISH")
    )


@dataclass(frozen=True)
class MarketDayClassification:
    day_type: str  # STRONG_TREND | WEAK_TREND | RANGE | EVENT_RISK
    block_directional: bool
    allow_mean_reversion: bool
    risk_size_multiplier: float
    detail: str
    today_range: float | None = None
    avg_prior_range: float | None = None
    range_ratio: float | None = None


def _session_date(local_dt: datetime) -> date:
    t = local_dt.time()
    if t < time(9, 15):
        return local_dt.date() - timedelta(days=1)
    return local_dt.date()


def session_day_ranges_from_ohlc(
    *,
    open_times: list[datetime],
    highs: list[float],
    lows: list[float],
    app_timezone: str,
) -> dict[date, float]:
    """Map NSE session date → high-low range for that session."""
    tz = ZoneInfo(app_timezone)
    ranges: dict[date, tuple[float, float]] = {}
    for ot, hi, lo in zip(open_times, highs, lows):
        local = ot.astimezone(tz) if ot.tzinfo else ot.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
        sd = _session_date(local)
        prev = ranges.get(sd)
        if prev is None:
            ranges[sd] = (float(lo), float(hi))
        else:
            ranges[sd] = (min(prev[0], float(lo)), max(prev[1], float(hi)))
    return {d: hi - lo for d, (lo, hi) in ranges.items()}


def classify_market_day(
    *,
    decision: RegimeDecision,
    highs_5m: list[float],
    lows_5m: list[float],
    open_times_5m: list[datetime],
    hourly_highs: list[float],
    hourly_lows: list[float],
    hourly_open_times: list[datetime],
    now_utc: datetime,
    app_timezone: str,
    params: StrategyParams,
) -> MarketDayClassification:
    """
    Classify today's session for strategy routing.

    RANGE when today's range is compressed vs recent session-day averages.
    STRONG_TREND / WEAK_TREND map to Tier 1 / Tier 2 momentum participation.
    """
    local_now = now_utc.astimezone(ZoneInfo(app_timezone))
    today = _session_date(local_now)
    today_iso = today.isoformat()

    if today_iso in params.event_risk_dates:
        return MarketDayClassification(
            day_type="EVENT_RISK",
            block_directional=True,
            allow_mean_reversion=False,
            risk_size_multiplier=0.0,
            detail=f"event_risk_date={today_iso}",
        )

    # Today's range from 5m session bars (more responsive intraday).
    today_range: float | None = None
    if open_times_5m and len(open_times_5m) == len(highs_5m) == len(lows_5m):
        ranges_5m = session_day_ranges_from_ohlc(
            open_times=open_times_5m,
            highs=highs_5m,
            lows=lows_5m,
            app_timezone=app_timezone,
        )
        today_range = ranges_5m.get(today)

    # Prior session ranges from 1h history (up to 5 prior days).
    prior_ranges: list[float] = []
    if hourly_open_times and len(hourly_open_times) == len(hourly_highs) == len(hourly_lows):
        ranges_1h = session_day_ranges_from_ohlc(
            open_times=hourly_open_times,
            highs=hourly_highs,
            lows=hourly_lows,
            app_timezone=app_timezone,
        )
        for d in sorted(ranges_1h.keys(), reverse=True):
            if d >= today:
                continue
            prior_ranges.append(ranges_1h[d])
            if len(prior_ranges) >= 5:
                break

    avg_prior = sum(prior_ranges) / len(prior_ranges) if prior_ranges else None
    range_ratio: float | None = None
    is_range_day = False
    if today_range is not None and avg_prior is not None and avg_prior > 0:
        range_ratio = today_range / avg_prior
        is_range_day = range_ratio < params.range_day_ratio_threshold

    tier = (decision.tier or "").upper()

    # Confirmed Tier 1/2 wins over compressed-range chop label (trade the trend signal).
    if params.tier12_overrides_range_day and is_confirmed_trend_regime(decision):
        range_note = ""
        if is_range_day and range_ratio is not None:
            range_note = f"; chop_range_ratio={range_ratio:.3f} ignored_for_trend_tier"
        if tier == "TIER_1":
            return MarketDayClassification(
                day_type="STRONG_TREND",
                block_directional=False,
                allow_mean_reversion=False,
                risk_size_multiplier=1.0,
                detail=(
                    f"strong_trend tier={tier} macro={decision.macro_direction}{range_note}"
                ),
                today_range=today_range,
                avg_prior_range=avg_prior,
                range_ratio=range_ratio,
            )
        return MarketDayClassification(
            day_type="WEAK_TREND",
            block_directional=False,
            allow_mean_reversion=False,
            risk_size_multiplier=params.weak_trend_risk_mult,
            detail=f"weak_trend tier={tier} macro={decision.macro_direction}{range_note}",
            today_range=today_range,
            avg_prior_range=avg_prior,
            range_ratio=range_ratio,
        )

    if is_range_day:
        return MarketDayClassification(
            day_type="RANGE",
            block_directional=True,
            allow_mean_reversion=params.mean_reversion_enabled,
            risk_size_multiplier=1.0,
            detail=(
                f"compressed_range ratio={range_ratio:.3f} "
                f"< threshold={params.range_day_ratio_threshold}"
            ),
            today_range=today_range,
            avg_prior_range=avg_prior,
            range_ratio=range_ratio,
        )

    if tier == "TIER_1" and decision.confirmation_passed and decision.macro_direction in (
        "BULLISH",
        "BEARISH",
    ):
        return MarketDayClassification(
            day_type="STRONG_TREND",
            block_directional=False,
            allow_mean_reversion=False,
            risk_size_multiplier=1.0,
            detail=f"strong_trend tier={tier} macro={decision.macro_direction}",
            today_range=today_range,
            avg_prior_range=avg_prior,
            range_ratio=range_ratio,
        )

    if tier == "TIER_2" and decision.confirmation_passed and decision.macro_direction in (
        "BULLISH",
        "BEARISH",
    ):
        return MarketDayClassification(
            day_type="WEAK_TREND",
            block_directional=False,
            allow_mean_reversion=False,
            risk_size_multiplier=params.weak_trend_risk_mult,
            detail=f"weak_trend tier={tier} macro={decision.macro_direction}",
            today_range=today_range,
            avg_prior_range=avg_prior,
            range_ratio=range_ratio,
        )

    # Tier 3 / unconfirmed — treat as range-like for directional momentum.
    return MarketDayClassification(
        day_type="RANGE",
        block_directional=True,
        allow_mean_reversion=params.mean_reversion_enabled,
        risk_size_multiplier=1.0,
        detail=f"no_trend_confirmation tier={tier} macro={decision.macro_direction}",
        today_range=today_range,
        avg_prior_range=avg_prior,
        range_ratio=range_ratio,
    )
