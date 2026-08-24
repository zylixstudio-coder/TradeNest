"""Milestone 2 — Version 1 §7 equity risk sizing + drawdown lot reduction (§8 drawdown rows)."""

from __future__ import annotations


def lots_from_version1_equity_risk(
    equity_inr: float,
    effective_risk_fraction: float,
    risk_per_unit: float,
    index_lot_size: int,
    *,
    max_lots_cap: int,
) -> int:
    """
    §7 — max risk INR for the trade ≈ equity × effective_risk_fraction; lots = floor(risk_inr / per_lot_budget).

    Per-lot budget uses underlying ``risk_per_unit`` (index points) × index lot size (same units as ``risk_budget_inr``).
    """
    if equity_inr <= 0 or effective_risk_fraction <= 0 or risk_per_unit <= 0 or index_lot_size <= 0:
        return 1
    risk_inr = float(equity_inr) * float(effective_risk_fraction)
    per_lot = float(risk_per_unit) * float(index_lot_size)
    if per_lot < 1e-12:
        return 1
    raw = risk_inr / per_lot
    lots = max(1, int(raw))
    cap = max(1, int(max_lots_cap))
    return min(lots, cap)


def quantity_lots_after_drawdown(
    baseline_lots: int,
    *,
    peak_equity_inr: float,
    current_equity_inr: float,
    reduce_threshold_pct: float = 0.15,
    reset_threshold_pct: float = 0.25,
) -> tuple[int, float, str]:
    """
    Above ``reduce_threshold_pct`` drawdown from peak: baseline − 1 lot (min 1).
    At or above ``reset_threshold_pct``: force 1 lot.

    Returns ``(effective_lots, drawdown_pct, reason_tag)``.
    """
    base = max(1, int(baseline_lots))
    if peak_equity_inr <= 1e-9:
        return base, 0.0, "peak_uninitialized"
    dd = max(0.0, (float(peak_equity_inr) - float(current_equity_inr)) / float(peak_equity_inr))
    if dd >= float(reset_threshold_pct):
        return 1, dd, "drawdown_ge_reset_one_lot"
    if dd >= float(reduce_threshold_pct):
        return max(1, base - 1), dd, "drawdown_reduce_minus_one_lot"
    return base, dd, "baseline_lots"
