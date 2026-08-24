"""Select broker execution adapter (Kite, Dhan, or Upstox)."""

from __future__ import annotations

from typing import Any

from .broker_types import BrokerExecutionService
from .dhan_execution import DhanExecutionService
from .kite_execution import KiteExecutionService
from .upstox_execution import UpstoxExecutionService


def broker_execution_provider(cfg: dict[str, Any]) -> str:
    return (cfg.get("BROKER_EXECUTION_PROVIDER") or "kite").strip().lower()


def build_execution_service(cfg: dict[str, Any]) -> BrokerExecutionService:
    provider = broker_execution_provider(cfg)
    if provider == "dhan":
        return DhanExecutionService(cfg)
    if provider == "upstox":
        return UpstoxExecutionService(cfg)
    if provider not in ("kite", ""):
        raise ValueError(f"Unknown BROKER_EXECUTION_PROVIDER={provider!r} (use kite, dhan, or upstox)")
    return KiteExecutionService(cfg)


def execution_order_product(cfg: dict[str, Any]) -> str:
    """Product string passed to place_market_option_order (broker-specific mapping inside adapter)."""
    if broker_execution_provider(cfg) == "dhan":
        return str(cfg.get("DHAN_PRODUCT") or "INTRADAY")
    if broker_execution_provider(cfg) == "upstox":
        return str(cfg.get("UPSTOX_PRODUCT") or "D")
    return str(cfg.get("KITE_PRODUCT") or "MIS")


def execution_rejects_non_intraday(cfg: dict[str, Any]) -> bool:
    raw = cfg.get("REJECT_NON_MIS_PRODUCT", False)
    reject = raw if isinstance(raw, bool) else str(raw).lower() == "true"
    if not reject:
        return False
    prod = execution_order_product(cfg).strip().upper()
    if broker_execution_provider(cfg) == "dhan":
        return prod != "INTRADAY"
    if broker_execution_provider(cfg) == "upstox":
        return prod != "D"
    return prod != "MIS"
