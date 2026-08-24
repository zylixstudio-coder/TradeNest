"""Per-instrument timeframe toggles for regime, entry gates, and data sync."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from .instrument_profiles import get_instrument_profile, resolve_trading_instrument


@dataclass(frozen=True)
class InstrumentTimeframeDefaults:
    use_4h: bool
    use_1h: bool
    use_15m: bool
    use_1m: bool


INSTRUMENT_TIMEFRAME_DEFAULTS: dict[str, InstrumentTimeframeDefaults] = {
    "NIFTY": InstrumentTimeframeDefaults(use_4h=True, use_1h=True, use_15m=True, use_1m=False),
    "SENSEX": InstrumentTimeframeDefaults(use_4h=True, use_1h=True, use_15m=True, use_1m=False),
    "GOLD": InstrumentTimeframeDefaults(use_4h=True, use_1h=True, use_15m=True, use_1m=False),
    "GOLD MINI": InstrumentTimeframeDefaults(use_4h=True, use_1h=True, use_15m=True, use_1m=False),
}


@dataclass(frozen=True)
class TimeframePolicy:
    """When a flag is false, trading logic skips that timeframe entirely."""

    use_4h_macro: bool
    use_2h_macro: bool
    use_1h_macro: bool
    use_4h: bool
    use_2h: bool
    use_1h: bool
    use_15m: bool
    use_10m: bool = False
    use_1m: bool = False
    use_1d_macro: bool = False
    base_atr_timeframe: str = "5m"

    def as_dict(self) -> dict[str, Any]:
        return {
            "use_4h_macro": self.use_4h_macro,
            "use_2h_macro": self.use_2h_macro,
            "use_1h_macro": self.use_1h_macro,
            "use_4h": self.use_4h,
            "use_2h": self.use_2h,
            "use_1h": self.use_1h,
            "use_15m": self.use_15m,
            "use_1d_macro": self.use_1d_macro,
            "use_10m": self.use_10m,
            "use_1m": self.use_1m,
            "base_atr_timeframe": self.base_atr_timeframe,
        }

    def has_macro_source(self) -> bool:
        return self.macro_timeframe() is not None

    def macro_timeframe(self) -> str | None:
        """Main macro source priority: 4H -> 2H -> 1H -> 1D."""
        if self.use_4h_macro:
            return "4h"
        if self.use_2h_macro:
            return "2h"
        if self.use_1h_macro:
            return "1h"
        if self.use_1d_macro:
            return "1d"
        return None

    def regime_timeframes(self) -> tuple[str, ...]:
        out: list[str] = []
        macro_tf = self.macro_timeframe()
        if macro_tf:
            out.append(macro_tf)
        if self.use_4h and macro_tf != "4h":
            out.append("4h")
        if self.use_2h and macro_tf != "2h":
            out.append("2h")
        if self.use_1h and macro_tf != "1h":
            out.append("1h")
        if self.use_15m:
            out.append("15m")
        if self.use_10m or self.base_atr_timeframe == "10m":
            out.append("10m")
        if self.use_1m:
            out.append("1m")
        return tuple(out)

    def sync_timeframes(self) -> tuple[str, ...]:
        """Loop sync list: always 5m + chart helpers; optional trading TFs."""
        ordered = ["1m", "5m", "10m", "15m", "30m", "1h", "2h", "4h", "1d"]
        enabled = set(self.regime_timeframes()) | {"5m", "30m", "1d"}
        if self.base_atr_timeframe == "10m" or self.use_10m:
            enabled.add("10m")
        return tuple(tf for tf in ordered if tf in enabled)

    def entry_15m_alignment_enabled(self, config: dict[str, Any]) -> bool:
        if not self.use_15m:
            return False
        raw = config.get("V1_REQUIRE_15M_ALIGNMENT", True)
        if isinstance(raw, bool):
            return raw
        return str(raw).lower() == "true"

    def strict_regime_bar_timeframe(self, config: dict[str, Any]) -> str | None:
        """Which closed bar gates re-classification when strict regime mode is on."""
        strict_raw = config.get("V1_STRICT_4H_REGIME_STEP", False)
        strict = strict_raw if isinstance(strict_raw, bool) else str(strict_raw).lower() == "true"
        if not strict:
            return None
        return self.macro_timeframe()


def _env_bool(key: str) -> bool | None:
    if key not in os.environ:
        return None
    val = str(os.environ.get(key, "")).strip().lower()
    if val == "":
        return None
    return val in ("1", "true", "yes", "on")


def _pick_env_bool(key: str, default: bool) -> bool:
    val = _env_bool(key)
    return default if val is None else val


def resolve_timeframe_policy(config: dict[str, Any]) -> TimeframePolicy:
    instrument = resolve_trading_instrument(
        trading_instrument=str(config.get("TRADING_INSTRUMENT", "") or ""),
        symbols_csv=str(config.get("SYMBOLS", "NIFTY") or "NIFTY"),
    )
    defaults = INSTRUMENT_TIMEFRAME_DEFAULTS.get(
        instrument,
        INSTRUMENT_TIMEFRAME_DEFAULTS["NIFTY"],
    )
    _ = get_instrument_profile(instrument)

    if "TIMEFRAME_POLICY" in config and isinstance(config["TIMEFRAME_POLICY"], TimeframePolicy):
        return config["TIMEFRAME_POLICY"]

    use_10m = _pick_env_bool("V1_USE_10M", False)

    return TimeframePolicy(
        # Main macro source priority is 4H -> 2H -> 1H -> 1D. Lower TFs stay as confirmation layers.
        use_4h_macro=_pick_env_bool("V1_USE_4H_MACRO", defaults.use_4h),
        use_2h_macro=_pick_env_bool("V1_USE_2H_MACRO", False),
        use_1h_macro=_pick_env_bool("V1_USE_1H_MACRO", False),
        use_4h=_pick_env_bool("V1_USE_4H", defaults.use_4h),
        use_2h=_pick_env_bool("V1_USE_2H", False),
        use_1h=_pick_env_bool("V1_USE_1H", defaults.use_1h),
        use_15m=_pick_env_bool("V1_USE_15M", defaults.use_15m),
        use_10m=use_10m,
        use_1d_macro=_pick_env_bool("V1_USE_1D_MACRO", False),
        use_1m=_pick_env_bool("V1_USE_1M", defaults.use_1m),
        base_atr_timeframe="10m" if use_10m else "5m",
    )
