"""
Numeric policy from files/Version_1.txt §4–§7 (entry distances, stops, base risk, caps).
Env overrides are optional via Flask config keys documented in Settings.as_dict.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Version1TradingParams:
    # §4 Entry
    break_distance_atr: float = 0.3
    barrier_distance_atr: float = 0.6
    bos_swing_lookback: int = 12
    barrier_swing_lookback: int = 24
    structural_swing_lookback: int = 14
    # Prior ATR mean uses (atr_mean_window - 1) × 5m bars; 13 → ~1 hour baseline on 5m.
    atr_mean_window: int = 13
    atr_period: int = 14

    # §5 Stop caps (structural SL may not exceed this many multiples of 5m ATR)
    stop_cap_atr_tier1: float = 2.2
    stop_cap_atr_tier2: float = 1.8
    stop_cap_atr_tier3: float = 1.5
    # Optional fixed stop-loss percent by entry price (e.g., 1.5 => 1.5%).
    # 0 disables fixed-percent stops and keeps structural ATR-capped stops.
    fixed_stop_loss_pct: float = 0.0
    # Optional fixed target percent by entry price (e.g., 5 => 5%).
    fixed_target_price_pct: float = 0.0
    # Initial target expressed as reward multiple of the risk to stop.
    target_r_multiple: float = 2.0

    # §7 Base risk (fraction of equity, before time/daily multipliers)
    base_risk_tier1: float = 0.02
    base_risk_tier2: float = 0.0175
    base_risk_tier3: float = 0.0125

    # §7 Hard caps
    max_exposure_pct: float = 0.03
    daily_loss_cap_pct: float = 0.06
    max_open_trades: int = 1

    # Daily adaptation (risk multipliers on base)
    red_day_1_mult: float = 0.75
    red_day_2_mult: float = 0.60
    max_trades_after_two_red_days: int = 2

    # §7 — stop trading after N losing trades in the session (closed fills).
    max_loss_trades_per_day: int = 2

    @classmethod
    def from_app_config(cls, config: dict[str, Any]) -> Version1TradingParams:
        """Merge optional Flask config overrides (float/int keys)."""

        def g(name: str, default: float | int) -> float | int:
            v = config.get(name)
            return default if v is None else v

        return cls(
            break_distance_atr=float(g("V1_BREAK_DISTANCE_ATR", cls.break_distance_atr)),
            barrier_distance_atr=float(g("V1_BARRIER_DISTANCE_ATR", cls.barrier_distance_atr)),
            bos_swing_lookback=int(g("V1_BOS_SWING_LOOKBACK", cls.bos_swing_lookback)),
            barrier_swing_lookback=int(g("V1_BARRIER_SWING_LOOKBACK", cls.barrier_swing_lookback)),
            structural_swing_lookback=int(
                g("V1_STRUCTURAL_SWING_LOOKBACK", cls.structural_swing_lookback)
            ),
            atr_mean_window=int(g("V1_ATR_MEAN_WINDOW", cls.atr_mean_window)),
            atr_period=int(g("V1_ATR_PERIOD", cls.atr_period)),
            stop_cap_atr_tier1=float(g("V1_STOP_CAP_ATR_TIER1", cls.stop_cap_atr_tier1)),
            stop_cap_atr_tier2=float(g("V1_STOP_CAP_ATR_TIER2", cls.stop_cap_atr_tier2)),
            stop_cap_atr_tier3=float(g("V1_STOP_CAP_ATR_TIER3", cls.stop_cap_atr_tier3)),
            fixed_stop_loss_pct=float(g("V1_FIXED_STOP_LOSS_PCT", cls.fixed_stop_loss_pct)),
            fixed_target_price_pct=float(g("V1_FIXED_TARGET_PRICE_PCT", cls.fixed_target_price_pct)),
            target_r_multiple=float(g("V1_TARGET_R_MULTIPLE", cls.target_r_multiple)),
            base_risk_tier1=float(g("V1_BASE_RISK_TIER1", cls.base_risk_tier1)),
            base_risk_tier2=float(g("V1_BASE_RISK_TIER2", cls.base_risk_tier2)),
            base_risk_tier3=float(g("V1_BASE_RISK_TIER3", cls.base_risk_tier3)),
            max_exposure_pct=float(g("V1_MAX_EXPOSURE_PCT", cls.max_exposure_pct)),
            daily_loss_cap_pct=float(g("V1_DAILY_LOSS_CAP_PCT", cls.daily_loss_cap_pct)),
            max_open_trades=int(g("V1_MAX_OPEN_TRADES", cls.max_open_trades)),
            red_day_1_mult=float(g("V1_RED_DAY_1_MULT", cls.red_day_1_mult)),
            red_day_2_mult=float(g("V1_RED_DAY_2_MULT", cls.red_day_2_mult)),
            max_trades_after_two_red_days=int(
                g("V1_MAX_TRADES_TWO_RED_DAYS", cls.max_trades_after_two_red_days)
            ),
            max_loss_trades_per_day=int(g("V1_MAX_LOSS_TRADES_PER_DAY", cls.max_loss_trades_per_day)),
        )
