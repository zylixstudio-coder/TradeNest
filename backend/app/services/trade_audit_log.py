"""
Version 1 trade audit: persist only entry time, tier, risk (INR budget), R-multiple, equity snapshot.

Used for ``MILESTONE2_POSITION_OPENED`` / ``MILESTONE2_POSITION_CLOSED`` ``system_events`` payloads
when ``TRADE_AUDIT_MINIMAL_PAYLOAD`` is true.
"""

from __future__ import annotations

from datetime import datetime


def trade_audit_open_payload(
    *,
    entry_time_utc: datetime,
    tier_at_entry: str,
    risk_budget_inr: float,
    equity_mtm_inr: float,
    entry_level_price: float | None = None,
    signal_level_source: str | None = None,
    signal_level_symbol: str | None = None,
    signal_level_time_utc: str | None = None,
) -> dict:
    out = {
        "entry_time_utc": entry_time_utc.isoformat(),
        "tier_at_entry": tier_at_entry,
        "risk_budget_inr": float(risk_budget_inr),
        "r_multiple": None,
        "equity_mtm_inr": float(equity_mtm_inr),
    }
    if entry_level_price is not None:
        out["entry_level_price"] = float(entry_level_price)
    if signal_level_source:
        out["signal_level_source"] = str(signal_level_source)
    if signal_level_symbol:
        out["signal_level_symbol"] = str(signal_level_symbol)
    if signal_level_time_utc:
        out["signal_level_time_utc"] = str(signal_level_time_utc)
    return out


def trade_audit_close_payload(
    *,
    entry_time_utc: datetime,
    tier_at_entry: str,
    risk_budget_inr: float,
    r_multiple: float | None,
    equity_mtm_inr: float,
    net_day_pnl_inr: float | None = None,
    entry_level_price: float | None = None,
    exit_level_price: float | None = None,
    reason: str | None = None,
    signal_level_source: str | None = None,
    signal_level_symbol: str | None = None,
    signal_level_time_utc: str | None = None,
) -> dict:
    out = {
        "entry_time_utc": entry_time_utc.isoformat(),
        "tier_at_entry": tier_at_entry,
        "risk_budget_inr": float(risk_budget_inr),
        "r_multiple": float(r_multiple) if r_multiple is not None else None,
        "equity_mtm_inr": float(equity_mtm_inr),
    }
    if net_day_pnl_inr is not None:
        out["net_day_pnl_inr"] = float(net_day_pnl_inr)
    if entry_level_price is not None:
        out["entry_level_price"] = float(entry_level_price)
    if exit_level_price is not None:
        out["exit_level_price"] = float(exit_level_price)
    if reason:
        out["reason"] = str(reason)
    if signal_level_source:
        out["signal_level_source"] = str(signal_level_source)
    if signal_level_symbol:
        out["signal_level_symbol"] = str(signal_level_symbol)
    if signal_level_time_utc:
        out["signal_level_time_utc"] = str(signal_level_time_utc)
    return out
