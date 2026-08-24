"""15-minute higher-timeframe alignment gate for entries (last close vs prior)."""

from __future__ import annotations

from .entry_stack import StackStep


def direction_from_15m_closes(closes_15m: list[float]) -> str:
    """BULLISH / BEARISH / RANGE from last two closed 15m bars."""
    if len(closes_15m) < 2:
        return "RANGE"
    latest, prior = float(closes_15m[-1]), float(closes_15m[-2])
    if latest > prior:
        return "BULLISH"
    if latest < prior:
        return "BEARISH"
    return "RANGE"


def evaluate_15m_alignment_step(
    proposed_side: str | None,
    closes_15m: list[float],
    *,
    enabled: bool,
) -> StackStep:
    """
    When enabled, proposed LONG requires bullish 15m (close[-1] > close[-2]);
    SHORT requires bearish 15m. Skips (passes) when filter off or no side yet.
    """
    if not enabled:
        return StackStep(key="htf_15m_alignment", passed=True, detail="disabled")

    if proposed_side is None:
        return StackStep(
            key="htf_15m_alignment",
            passed=True,
            detail="no_proposed_side_skip",
        )

    if len(closes_15m) < 2:
        return StackStep(
            key="htf_15m_alignment",
            passed=False,
            detail=f"need ≥2 closed 15m bars, have {len(closes_15m)}",
        )

    direction = direction_from_15m_closes(closes_15m)
    side = proposed_side.strip().upper()
    latest, prior = float(closes_15m[-1]), float(closes_15m[-2])

    if direction == "RANGE":
        return StackStep(
            key="htf_15m_alignment",
            passed=False,
            detail=f"15m_flat close={latest:.2f} prior={prior:.2f}",
        )

    need = "BULLISH" if side == "LONG" else "BEARISH"
    ok = direction == need
    return StackStep(
        key="htf_15m_alignment",
        passed=ok,
        detail=(
            f"15m={direction} need={need} for {side} close={latest:.2f} prior={prior:.2f}"
            if ok
            else f"15m={direction} conflicts with {side} close={latest:.2f} prior={prior:.2f}"
        ),
    )
