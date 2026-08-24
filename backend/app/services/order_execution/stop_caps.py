"""Version 1 §5 — tier stop caps in units of 5m ATR."""

from __future__ import annotations

from .version1_spec import Version1TradingParams


def max_stop_atr_for_tier(tier: str, params: Version1TradingParams) -> float:
    if tier == "TIER_1":
        return params.stop_cap_atr_tier1
    if tier == "TIER_2":
        return params.stop_cap_atr_tier2
    return params.stop_cap_atr_tier3
