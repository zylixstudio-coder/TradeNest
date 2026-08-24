"""Version 1 §12 — Greeks validation for option strike selection (delta/gamma/theta)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GreeksThresholds:
    delta_min: float = 0.45
    delta_max: float = 0.60
    gamma_min: float = 0.04
    gamma_max: float | None = 0.08
    theta_floor: float = -2.0

    @classmethod
    def from_app_config(cls, config: dict[str, Any]) -> GreeksThresholds:
        def g(name: str, default: float) -> float:
            v = config.get(name)
            return default if v is None else float(v)

        def gm() -> float | None:
            raw = config.get("V1_GREEKS_GAMMA_MAX")
            if raw is None or str(raw).strip() == "":
                return cls.gamma_max
            s = str(raw).strip().lower()
            if s in ("none", "off", "false"):
                return None
            return float(raw)

        return cls(
            delta_min=g("V1_GREEKS_DELTA_MIN", cls.delta_min),
            delta_max=g("V1_GREEKS_DELTA_MAX", cls.delta_max),
            gamma_min=g("V1_GREEKS_GAMMA_MIN", cls.gamma_min),
            gamma_max=gm(),
            theta_floor=g("V1_GREEKS_THETA_FLOOR", cls.theta_floor),
        )


def evaluate_greeks_gate(
    greeks: dict[str, Any] | None,
    thresholds: GreeksThresholds,
    *,
    skip_if_missing: bool,
) -> tuple[bool, str]:
    """
    Bot filter: Delta in band, Gamma ≥ min, Theta > floor (strictly above -2 when floor=-2).

    `greeks` uses Kite-style keys: delta, gamma, theta (may be None from broker).
    """
    if not greeks:
        if skip_if_missing:
            return True, "greeks_skipped_missing_quote"
        return False, "greeks_missing"

    def _f(key: str) -> float | None:
        raw = greeks.get(key)
        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    d = _f("delta")
    g = _f("gamma")
    t = _f("theta")

    if d is None or g is None or t is None:
        if skip_if_missing:
            return True, "greeks_skipped_partial_quote"
        return False, f"greeks_incomplete delta={d} gamma={g} theta={t}"

    if not (thresholds.delta_min <= abs(d) <= thresholds.delta_max):
        return False, f"delta|.|={abs(d):.4f} outside [{thresholds.delta_min},{thresholds.delta_max}]"

    if g < thresholds.gamma_min:
        return False, f"gamma={g:.6f} < {thresholds.gamma_min}"

    if thresholds.gamma_max is not None and g > thresholds.gamma_max:
        return False, f"gamma={g:.6f} > ideal_max {thresholds.gamma_max}"

    if t <= thresholds.theta_floor:
        return False, f"theta={t:.4f} <= floor {thresholds.theta_floor}"

    return True, "greeks_ok"


def extract_greeks_from_kite_quote(quote_entry: dict[str, Any]) -> dict[str, float] | None:
    """Pull nested `greeks` dict from a single instrument quote payload."""
    g = quote_entry.get("greeks")
    if not isinstance(g, dict):
        return None
    out: dict[str, float] = {}
    for k in ("delta", "gamma", "theta", "vega"):
        if k in g and g[k] is not None:
            try:
                out[k] = float(g[k])
            except (TypeError, ValueError):
                continue
    return out if out else None
