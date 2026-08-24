"""Normalize Dhan order postbacks into ``system_events`` for real-time logging."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .system_event_log import persist_system_event

_TERMINAL_STATUSES = frozenset({"REJECTED", "CANCELLED", "EXPIRED"})
_TRADED_STATUSES = frozenset({"TRADED", "PART_TRADED"})


def normalize_dhan_postback(body: dict[str, Any]) -> dict[str, Any]:
    """Map Dhan postback JSON to a stable payload for DB + UI."""
    status = str(body.get("orderStatus") or body.get("order_status") or "").upper()
    return {
        "source": "dhan_postback",
        "order_id": body.get("orderId") or body.get("order_id"),
        "correlation_id": body.get("correlationId") or body.get("correlation_id"),
        "order_status": status or None,
        "transaction_type": body.get("transactionType") or body.get("transaction_type"),
        "trading_symbol": body.get("tradingSymbol") or body.get("trading_symbol"),
        "exchange_segment": body.get("exchangeSegment") or body.get("exchange_segment"),
        "product_type": body.get("productType") or body.get("product_type"),
        "quantity": body.get("quantity"),
        "filled_qty": body.get("filled_qty") or body.get("filledQty"),
        "average_traded_price": body.get("averageTradedPrice") or body.get("average_traded_price"),
        "oms_error": body.get("omsErrorDescription") or body.get("oms_error_description"),
        "received_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw": body,
    }


def event_type_for_dhan_status(status: str) -> str:
    s = (status or "").upper()
    if s in _TRADED_STATUSES:
        return "DHAN_ORDER_TRADED"
    if s in _TERMINAL_STATUSES:
        return "DHAN_ORDER_REJECTED"
    return "DHAN_ORDER_POSTBACK"


def record_dhan_postback(body: dict[str, Any]) -> dict[str, Any]:
    """Persist one postback; returns summary for HTTP response."""
    normalized = normalize_dhan_postback(body)
    status = normalized.get("order_status") or ""
    event_type = event_type_for_dhan_status(str(status))
    row = persist_system_event(event_type, normalized)
    return {
        "ok": True,
        "persisted": row is not None,
        "event_type": event_type,
        "event_id": row.id if row else None,
        "order_status": status,
    }
