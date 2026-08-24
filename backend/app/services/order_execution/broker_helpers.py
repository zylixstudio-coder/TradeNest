"""Broker-neutral helpers (reconcile, PnL) shared by orchestrator."""

from __future__ import annotations

from typing import Any

from ...models import Position


def reconcile_db_vs_broker_open(session: Any, broker_qty_by_symbol: dict[str, int]) -> list[dict[str, Any]]:
    """Emit notes when DB shows OPEN but broker has flat for that option symbol."""
    open_rows = session.query(Position).filter_by(status="OPEN").all()
    events: list[dict[str, Any]] = []
    for pos in open_rows:
        sym = pos.option_tradingsymbol
        if not sym:
            continue
        net = broker_qty_by_symbol.get(sym, 0)
        if net == 0:
            events.append(
                {
                    "type": "db_open_broker_flat",
                    "position_id": pos.id,
                    "tradingsymbol": sym,
                }
            )
    return events


def day_position_last_price_inr(
    positions_payload: dict[str, Any] | None, tradingsymbol: str
) -> float | None:
    """Last traded price for an open day position (option LTP), if broker provides it."""
    if not positions_payload or not isinstance(positions_payload, dict) or not tradingsymbol:
        return None
    day = positions_payload.get("day") or []
    if not isinstance(day, list):
        return None
    for p in day:
        if not isinstance(p, dict):
            continue
        if str(p.get("tradingsymbol") or "") != tradingsymbol:
            continue
        for key in ("last_price", "ltp", "close_price"):
            raw = p.get(key)
            if raw is None:
                continue
            try:
                val = float(raw)
            except (TypeError, ValueError):
                continue
            if val > 0:
                return val
    return None


def approximate_day_unrealized_inr(positions_payload: dict[str, Any] | None) -> float:
    if not positions_payload or not isinstance(positions_payload, dict):
        return 0.0
    day = positions_payload.get("day") or []
    if not isinstance(day, list):
        return 0.0
    total = 0.0
    for p in day:
        if not isinstance(p, dict):
            continue
        pnl = p.get("pnl")
        if pnl is None:
            continue
        try:
            total += float(pnl)
        except (TypeError, ValueError):
            continue
    return total
