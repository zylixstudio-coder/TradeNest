"""Version 1 §4–§6 trade plan: entry reference (underlying), structural stop, configurable R target."""

from __future__ import annotations

from dataclasses import dataclass

from .structural_levels import structural_stop_long, structural_stop_short
from .version1_spec import Version1TradingParams


@dataclass(frozen=True)
class TradePlan:
    entry_price: float
    stop_price: float
    target_price: float
    risk_per_unit: float
    stop_detail: str
    target_detail: str
    target_r_multiple: float = 2.0


def build_trade_plan(
    side: str,
    entry_price: float,
    highs_5m: list[float],
    lows_5m: list[float],
    atr_now: float,
    tier: str,
    params: Version1TradingParams,
) -> TradePlan:
    fixed_pct = float(getattr(params, "fixed_stop_loss_pct", 0.0) or 0.0)
    fixed_target_pct = float(getattr(params, "fixed_target_price_pct", 0.0) or 0.0)
    target_r_multiple = float(getattr(params, "target_r_multiple", 2.0) or 0.0)
    if fixed_pct > 0:
        frac = fixed_pct / 100.0
        if frac > 1.0:
            raise ValueError("fixed_stop_loss_pct must be between 0 and 100")
        if side == "LONG":
            stop = float(entry_price) * (1.0 - frac)
            risk = entry_price - stop
        else:
            stop = float(entry_price) * (1.0 + frac)
            risk = stop - entry_price
        detail = f"fixed_pct_{fixed_pct:g}"
    elif side == "LONG":
        stop, detail = structural_stop_long(entry_price, lows_5m, atr_now, tier, params)
        risk = entry_price - stop
    else:
        stop, detail = structural_stop_short(entry_price, highs_5m, atr_now, tier, params)
        risk = stop - entry_price
    if risk <= 0:
        raise ValueError("Non-positive risk after structural stop - check data/stops.")

    if fixed_target_pct > 0:
        target_frac = fixed_target_pct / 100.0
        if target_frac > 1.0:
            raise ValueError("fixed_target_price_pct must be between 0 and 100")
        if side == "LONG":
            target = float(entry_price) * (1.0 + target_frac)
        else:
            target = float(entry_price) * (1.0 - target_frac)
        target_detail = f"fixed_target_pct_{fixed_target_pct:g}"
    else:
        if target_r_multiple <= 0:
            raise ValueError("target_r_multiple must be greater than 0")
        if side == "LONG":
            target = entry_price + target_r_multiple * risk
        else:
            target = entry_price - target_r_multiple * risk
        target_detail = f"r_multiple_{target_r_multiple:g}"

    return TradePlan(
        entry_price=entry_price,
        stop_price=stop,
        target_price=target,
        risk_per_unit=risk,
        stop_detail=detail,
        target_detail=target_detail,
        target_r_multiple=target_r_multiple,
    )
