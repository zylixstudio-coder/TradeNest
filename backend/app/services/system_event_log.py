"""Persist structured rows to ``system_events`` (always-on for trade & broker webhooks)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from ..extensions import db
from ..models import SystemEvent

logger = logging.getLogger("trading_bot")

# Written even when LOG_OPERATIONAL_SYSTEM_EVENTS=false
_ALWAYS_PERSIST_EVENT_TYPES = frozenset(
    {
        "TRADE_POSITION_OPENED",
        "TRADE_POSITION_CLOSED",
        "TRADE_CLOSE_FAILED",
        "TRADE_OPEN_RETRY",
        "TRADE_SKIP_OPEN",
        "TRADE_OPEN_FAILED",
        "REGIME_CYCLE_SYMBOL_FAILED",
        "DHAN_POSTBACK",
        "DHAN_ORDER_POSTBACK",
    }
)


def should_persist_system_event(event_type: str, *, log_operational: bool) -> bool:
    if log_operational:
        return True
    if event_type in _ALWAYS_PERSIST_EVENT_TYPES:
        return True
    return event_type.startswith("DHAN_")


def persist_system_event(
    event_type: str,
    payload: dict[str, Any],
    *,
    event_time: datetime | None = None,
    log_operational: bool | None = None,
) -> SystemEvent | None:
    """
    Insert one system_events row. Returns the row when persisted, else None (logged only).
    """
    from flask import current_app

    if log_operational is None:
        raw = current_app.config.get("LOG_OPERATIONAL_SYSTEM_EVENTS", True)
        log_operational = raw if isinstance(raw, bool) else str(raw).lower() == "true"

    if not should_persist_system_event(event_type, log_operational=log_operational):
        logger.info("%s %s", event_type, payload)
        return None

    row = SystemEvent(
        event_type=event_type,
        event_time=event_time or datetime.now(timezone.utc),
        payload=payload,
    )
    db.session.add(row)
    db.session.commit()
    logger.info("%s %s", event_type, payload)
    return row
