"""Strategy upgrades from files/strategy-by-claude: sandbox toggles, market-day filter, exits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _config_bool(cfg: dict[str, Any], key: str, default: bool = False) -> bool:
    raw = cfg.get(key, default)
    if isinstance(raw, bool):
        return raw
    return str(raw).lower() == "true"


@dataclass(frozen=True)
class StrategyParams:
    # Part A — sandbox (more trades for testing)
    sandbox_mode: bool = False
    sandbox_allow_tier3: bool = True
    sandbox_skip_atr_expansion: bool = True
    sandbox_skip_range_block: bool = False
    require_bos_entry: bool = True
    require_choch_entry: bool = False
    choch_reversal_mode: bool = False
    choch_swing_lookback: int = 6
    choch_reversal_lookback: int = 12
    choch_distance_atr: float = 0.1
    sandbox_atr_period: int = 10
    sandbox_atr_mean_window: int = 8

    # Part B1 — market-day classifier
    market_day_classifier_enabled: bool = True
    range_day_ratio_threshold: float = 0.5
    event_risk_dates: frozenset[str] = frozenset()

    # When Tier 1/2 is confirmed, use momentum even on compressed-range (chop) days.
    tier12_overrides_range_day: bool = True

    # Part B2 — mean reversion on range days
    mean_reversion_enabled: bool = True
    mean_reversion_bb_period: int = 20
    mean_reversion_bb_std: float = 2.0
    mean_reversion_rsi_period: int = 14
    mean_reversion_rsi_oversold: float = 30.0
    mean_reversion_rsi_overbought: float = 70.0

    # Part B3 — smarter structure exits
    structure_exit_confirm_bars: int = 2
    structure_exit_atr_buffer: float = 0.2
    min_bars_before_structure_exit: int = 1
    tenkan_exit_only_when_losing: bool = False

    # Part B4 — theta-aware rules
    theta_flat_exit_minutes: float = 20.0
    theta_flat_exit_max_r: float = 0.3
    theta_flat_only_when_losing: bool = False
    universal_under_half_r_wait_minutes: int = 120
    universal_under_half_r_min_r: float = 0.5
    late_session_cutoff_hour: int = 14
    late_session_cutoff_minute: int = 30
    weak_trend_risk_mult: float = 0.5

    # 15m HTF entry filter: last 15m close direction must match proposed side
    require_15m_alignment: bool = True
    require_vwap_entry: bool = False
    vwap_window: int = 0

    @classmethod
    def from_app_config(cls, config: dict[str, Any]) -> StrategyParams:
        dates_raw = config.get("V1_EVENT_RISK_DATES") or ""
        dates: set[str] = set()
        if isinstance(dates_raw, str) and dates_raw.strip():
            for part in dates_raw.split(","):
                d = part.strip()
                if d:
                    dates.add(d)

        def g_int(name: str, default: int) -> int:
            v = config.get(name)
            return default if v is None else int(v)

        def g_float(name: str, default: float) -> float:
            v = config.get(name)
            return default if v is None else float(v)

        return cls(
            sandbox_mode=_config_bool(config, "SANDBOX_MODE", False),
            sandbox_allow_tier3=_config_bool(config, "SANDBOX_ALLOW_TIER3", True),
            sandbox_skip_atr_expansion=_config_bool(config, "SANDBOX_SKIP_ATR_EXPANSION", True),
            sandbox_skip_range_block=_config_bool(config, "SANDBOX_SKIP_RANGE_BLOCK", False),
            require_bos_entry=_config_bool(config, "V1_REQUIRE_BOS_ENTRY", True),
            require_choch_entry=_config_bool(config, "V1_REQUIRE_CHOCH_ENTRY", False),
            choch_reversal_mode=_config_bool(config, "V1_CHOCH_REVERSAL_MODE", False),
            choch_swing_lookback=g_int("V1_CHOCH_SWING_LOOKBACK", 6),
            choch_reversal_lookback=g_int("V1_CHOCH_REVERSAL_LOOKBACK", 12),
            choch_distance_atr=g_float("V1_CHOCH_DISTANCE_ATR", 0.1),
            sandbox_atr_period=g_int("SANDBOX_ATR_PERIOD", 10),
            sandbox_atr_mean_window=g_int("SANDBOX_ATR_MEAN_WINDOW", 8),
            market_day_classifier_enabled=_config_bool(
                config, "V1_MARKET_DAY_CLASSIFIER_ENABLED", True
            ),
            range_day_ratio_threshold=g_float("V1_RANGE_DAY_RATIO_THRESHOLD", 0.5),
            event_risk_dates=frozenset(dates),
            tier12_overrides_range_day=_config_bool(
                config, "V1_TIER12_OVERRIDES_RANGE_DAY", True
            ),
            mean_reversion_enabled=_config_bool(config, "V1_MEAN_REVERSION_ENABLED", True),
            mean_reversion_bb_period=g_int("V1_MEAN_REVERSION_BB_PERIOD", 20),
            mean_reversion_bb_std=g_float("V1_MEAN_REVERSION_BB_STD", 2.0),
            mean_reversion_rsi_period=g_int("V1_MEAN_REVERSION_RSI_PERIOD", 14),
            mean_reversion_rsi_oversold=g_float("V1_MEAN_REVERSION_RSI_OVERSOLD", 30.0),
            mean_reversion_rsi_overbought=g_float("V1_MEAN_REVERSION_RSI_OVERBOUGHT", 70.0),
            structure_exit_confirm_bars=g_int("V1_STRUCTURE_EXIT_CONFIRM_BARS", 2),
            structure_exit_atr_buffer=g_float("V1_STRUCTURE_EXIT_ATR_BUFFER", 0.2),
            min_bars_before_structure_exit=g_int("V1_MIN_BARS_BEFORE_STRUCTURE_EXIT", 1),
            tenkan_exit_only_when_losing=_config_bool(config, "V1_TENKAN_EXIT_ONLY_WHEN_LOSING", False),
            theta_flat_exit_minutes=g_float("V1_THETA_FLAT_EXIT_MINUTES", 20.0),
            theta_flat_exit_max_r=g_float("V1_THETA_FLAT_EXIT_MAX_R", 0.3),
            theta_flat_only_when_losing=_config_bool(config, "V1_THETA_FLAT_ONLY_WHEN_LOSING", False),
            universal_under_half_r_wait_minutes=g_int(
                "V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES", 120
            ),
            universal_under_half_r_min_r=g_float("V1_UNIVERSAL_UNDER_HALF_R_MIN_R", 0.5),
            late_session_cutoff_hour=g_int("V1_LATE_SESSION_CUTOFF_HOUR", 14),
            late_session_cutoff_minute=g_int("V1_LATE_SESSION_CUTOFF_MINUTE", 30),
            weak_trend_risk_mult=g_float("V1_WEAK_TREND_RISK_MULT", 0.5),
            require_15m_alignment=_config_bool(config, "V1_REQUIRE_15M_ALIGNMENT", True),
            require_vwap_entry=_config_bool(config, "V1_REQUIRE_VWAP_ENTRY", False),
            vwap_window=g_int("V1_VWAP_WINDOW", 0),
        )
