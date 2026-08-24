from __future__ import annotations

from dataclasses import dataclass

from ..timeframe_policy import TimeframePolicy


@dataclass
class RegimeDecision:
    tier: str
    macro_direction: str
    confirmation_passed: bool
    details: dict


def _macro_direction(closes: list[float]) -> str:
    latest = closes[-1]
    prior = closes[-2]
    if latest > prior:
        return "BULLISH"
    if latest < prior:
        return "BEARISH"
    return "RANGE"


def _confirm_stair(closes: list[float], macro_direction: str) -> bool:
    if macro_direction == "BULLISH":
        return closes[-1] > closes[-2] and closes[-2] > closes[-3]
    if macro_direction == "BEARISH":
        return closes[-1] < closes[-2] and closes[-2] < closes[-3]
    return False


_PASSED_DETAIL_KEYS = {
    "1h": "1h_alignment_passed",
    "2h": "two_hour_alignment_passed",
    "4h": "four_hour_alignment_passed",
    "1d": "one_day_alignment_passed",
    "15m": "fifteen_min_alignment_passed",
    "10m": "ten_min_alignment_passed",
    "1m": "one_min_alignment_passed",
}

def _layer_alignment(
    closes: list[float] | None,
    macro_direction: str,
    *,
    label: str,
) -> tuple[bool, dict]:
    if closes is None:
        passed_key = _PASSED_DETAIL_KEYS[label]
        return True, {f"confirm_{label}": None, passed_key: True, f"macro_{label}": None}
    if len(closes) < 3:
        raise ValueError(f"Not enough {label} candles to classify regime.")

    layer_macro = _macro_direction(closes)
    confirm = _confirm_stair(closes, layer_macro)
    passed = (
        layer_macro in ("BULLISH", "BEARISH")
        and layer_macro == macro_direction
        and confirm
    )
    passed_key = _PASSED_DETAIL_KEYS[label]
    return passed, {
        f"macro_{label}": layer_macro,
        f"confirm_{label}": confirm,
        passed_key: passed,
    }


def _tier_reason(macro_direction: str, confirmation_passed: bool, tier_atr: float | None) -> str:
    if macro_direction == "RANGE":
        return "macro_range"
    if not confirmation_passed:
        return "confirmation_failed"
    if tier_atr is None:
        return "base_atr_missing"
    if tier_atr >= 1.2:
        return "tier_1_threshold_passed"
    return "tier_2_threshold_not_met"


class RegimeEngine:
    """
    Regime classification driven by TimeframePolicy.

    Main macro source is selected from 4H / 2H / 1H / 1D.
    Optional 15M/10M/1M confirmation layers can be enabled alongside the macro source.
    Tier uses the selected base ATR timeframe (5m or 10m). If the selected ATR is not
    available yet, tiering stays conservative.
    """

    def classify(
        self,
        atr_5m: float,
        policy: TimeframePolicy,
        close_1h: list[float] | None = None,
        close_2h: list[float] | None = None,
        close_4h: list[float] | None = None,
        close_1d: list[float] | None = None,
        close_15m: list[float] | None = None,
        close_10m: list[float] | None = None,
        close_1m: list[float] | None = None,
        atr_10m: float | None = None,
    ) -> RegimeDecision:
        macro_tf = policy.macro_timeframe()
        if macro_tf is None:
            raise ValueError(
                "Enable one main macro timeframe: V1_USE_4H_MACRO, V1_USE_2H_MACRO, V1_USE_1H_MACRO, or V1_USE_1D_MACRO."
            )

        base_atr_timeframe = str(policy.base_atr_timeframe or "5m").strip().lower()
        if base_atr_timeframe not in {"5m", "10m"}:
            base_atr_timeframe = "5m"
        tier_atr = atr_10m if base_atr_timeframe == "10m" else atr_5m
        tier_atr_source = base_atr_timeframe if tier_atr is not None else f"{base_atr_timeframe}_missing"

        details: dict = {
            "atr_5m": atr_5m,
            "atr_10m": atr_10m,
            "base_atr_timeframe": base_atr_timeframe,
            "tier_atr": tier_atr,
            "tier_atr_source": tier_atr_source,
            "timeframe_policy": policy.as_dict(),
        }
        alignments: list[bool] = []

        closes_by_tf = {
            "4h": close_4h,
            "2h": close_2h,
            "1h": close_1h,
            "1d": close_1d,
            "15m": close_15m,
            "10m": close_10m,
            "1m": close_1m,
        }
        macro_closes = closes_by_tf.get(macro_tf)
        if macro_closes is None or len(macro_closes) < 3:
            raise ValueError(f"Not enough {macro_tf} candles to classify regime.")

        macro_direction = _macro_direction(macro_closes)
        macro_source = f"{macro_tf}_close_vs_prior"
        details[f"close_{macro_tf}_last"] = macro_closes[-1]
        details[f"close_{macro_tf}_prev"] = macro_closes[-2]
        _, layer = _layer_alignment(macro_closes, macro_direction, label=macro_tf)
        details.update(layer)
        details["macro_source"] = macro_source

        for tf, enabled in (
            ("4h", policy.use_4h),
            ("2h", policy.use_2h),
            ("1h", policy.use_1h),
            ("15m", policy.use_15m),
            ("10m", policy.use_10m),
            ("1m", policy.use_1m),
        ):
            if tf == macro_tf:
                continue
            if enabled:
                ok, layer = _layer_alignment(closes_by_tf.get(tf), macro_direction, label=tf)
                alignments.append(ok)
                details.update(layer)
                closes = closes_by_tf.get(tf)
                if closes is not None:
                    details[f"close_{tf}_last"] = closes[-1]
                    details[f"close_{tf}_prev"] = closes[-2]
            else:
                passed_key = _PASSED_DETAIL_KEYS[tf]
                details.update(
                    {
                        f"macro_{tf}": None,
                        f"confirm_{tf}": None,
                        passed_key: True,
                    }
                )

        confirmation_passed = bool(alignments) and all(alignments)
        details["tier_reason"] = _tier_reason(macro_direction, confirmation_passed, tier_atr)
        tier = self._tier_from_signals(macro_direction, confirmation_passed, tier_atr)

        return RegimeDecision(
            tier=tier,
            macro_direction=macro_direction,
            confirmation_passed=confirmation_passed,
            details=details,
        )

    def _tier_from_signals(self, macro_direction: str, confirmation_passed: bool, tier_atr: float | None) -> str:
        if not confirmation_passed or macro_direction == "RANGE":
            return "TIER_3"
        if tier_atr is None:
            return "TIER_3"
        if tier_atr >= 1.2:
            return "TIER_1"
        return "TIER_2"
