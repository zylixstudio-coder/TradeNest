"""
Version 1 §7 — base tier risk × time multiplier × daily adaptation multipliers.
"""

from __future__ import annotations

from .version1_spec import Version1TradingParams


def base_risk_fraction_for_tier(tier: str, params: Version1TradingParams) -> float:
    if tier == "TIER_1":
        return params.base_risk_tier1
    if tier == "TIER_2":
        return params.base_risk_tier2
    return params.base_risk_tier3


def daily_risk_multiplier(consecutive_red_days: int, params: Version1TradingParams) -> float:
    if consecutive_red_days >= 2:
        return params.red_day_2_mult
    if consecutive_red_days == 1:
        return params.red_day_1_mult
    return 1.0


def effective_risk_fraction(
    tier: str,
    time_mult: float,
    consecutive_red_days: int,
    params: Version1TradingParams,
) -> float:
    base = base_risk_fraction_for_tier(tier, params)
    return base * time_mult * daily_risk_multiplier(consecutive_red_days, params)


def effective_max_trades_per_day(
    consecutive_red_days: int,
    baseline_max: int,
    params: Version1TradingParams,
) -> int:
    if consecutive_red_days >= 2:
        return min(baseline_max, params.max_trades_after_two_red_days)
    return baseline_max
