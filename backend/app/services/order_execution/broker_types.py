"""Shared broker execution types (Kite + Dhan + Upstox)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class OrderResult:
    dry_run: bool
    order_id: str | None
    raw: dict[str, Any]


class BrokerExecutionService(Protocol):
    def enabled(self) -> bool: ...

    def dry_run(self) -> bool: ...

    def fetch_positions_safe(self) -> tuple[dict[str, Any] | None, bool]: ...

    def quote_greeks(self, full_symbol: str) -> dict[str, float] | None: ...

    def nfo_instrument_rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]: ...

    def select_nifty_option_version1(
        self,
        spot: float,
        side: str,
        tier: str,
        thresholds: Any,
        calendar_date: Any,
        *,
        strike_step: int,
        skip_if_missing: bool,
    ) -> tuple[dict[str, float] | None, str | None, str]: ...

    def place_market_option_order(
        self,
        *,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        product: str,
    ) -> OrderResult: ...

    def day_positions_net_qty_by_symbol(self, snap: dict[str, Any] | None = None) -> dict[str, int]: ...

    def day_position_average_price(self, snap: dict[str, Any] | None, tradingsymbol: str) -> float | None: ...

    def weighted_average_fill_price(self, order_id: str | None) -> float | None: ...
