"""Version 1 §5 structural stop: swing ± ATR cap."""

from __future__ import annotations

from .stop_caps import max_stop_atr_for_tier
from .version1_spec import Version1TradingParams


def structural_stop_long(
    entry: float,
    lows: list[float],
    atr_now: float,
    tier: str,
    params: Version1TradingParams,
) -> tuple[float, str]:
    lb = max(3, params.structural_swing_lookback)
    if len(lows) < lb + 2:
        raise ValueError("Not enough lows for structural swing.")
    swing_low = min(lows[-(lb + 1) : -1])
    cap_dist = max_stop_atr_for_tier(tier, params) * atr_now
    struct_dist = entry - swing_low
    if struct_dist > cap_dist:
        return entry - cap_dist, "structural_capped_below_entry"
    return swing_low, "swing_low_uncapped"


def structural_stop_short(
    entry: float,
    highs: list[float],
    atr_now: float,
    tier: str,
    params: Version1TradingParams,
) -> tuple[float, str]:
    lb = max(3, params.structural_swing_lookback)
    if len(highs) < lb + 2:
        raise ValueError("Not enough highs for structural swing.")
    swing_high = max(highs[-(lb + 1) : -1])
    cap_dist = max_stop_atr_for_tier(tier, params) * atr_now
    struct_dist = swing_high - entry
    if struct_dist > cap_dist:
        return entry + cap_dist, "structural_capped_above_entry"
    return swing_high, "swing_high_uncapped"
