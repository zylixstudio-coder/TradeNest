"""Kite Connect: instruments cache, §12 strike selection, quotes (Greeks), orders, fills, reconcile."""

from __future__ import annotations

import logging
import time
from datetime import date
from typing import Any

import requests

from .broker_helpers import approximate_day_unrealized_inr as _approx_unreal
from .broker_helpers import reconcile_db_vs_broker_open
from .broker_types import OrderResult
from .greeks_gate import GreeksThresholds, evaluate_greeks_gate
from .strike_resolver import (
    find_tradingsymbol,
    nearest_option_expiry,
    strike_ladder_version1,
)

logger = logging.getLogger(__name__)


def configured_option_tradingsymbol(cfg: dict[str, Any], side: str) -> str | None:
    s = (side or "").upper()
    if s == "LONG":
        sym = (cfg.get("TRADE_OPTION_SYMBOL_CE") or cfg.get("MILESTONE2_OPTION_SYMBOL_CE") or "").strip()
    elif s == "SHORT":
        sym = (cfg.get("TRADE_OPTION_SYMBOL_PE") or cfg.get("MILESTONE2_OPTION_SYMBOL_PE") or "").strip()
    else:
        return None
    return sym or None


class KiteExecutionService:
    """
    Thin wrapper around kiteconnect. Requires KITE_API_KEY + KITE_ACCESS_TOKEN unless dry_run.
    """

    def __init__(self, app_config: dict[str, Any]) -> None:
        self._cfg = app_config
        self._profile = app_config.get("INSTRUMENT_PROFILE") or {}
        self._kite = None
        self._nfo_rows: list[dict[str, Any]] | None = None
        self._nfo_loaded_at: float = 0.0

    def broker_name(self) -> str:
        return "kite"

    def enabled(self) -> bool:
        return bool(self._cfg.get("KITE_API_KEY") and self._cfg.get("KITE_ACCESS_TOKEN"))

    def dry_run(self) -> bool:
        return bool(self._cfg.get("KITE_ORDER_DRY_RUN", True))

    def _client(self) -> Any:
        if self._kite is not None:
            return self._kite
        from kiteconnect import KiteConnect

        timeout = float(self._cfg.get("KITE_HTTP_TIMEOUT", 15))
        kite = KiteConnect(api_key=str(self._cfg["KITE_API_KEY"]), timeout=timeout)
        kite.set_access_token(str(self._cfg["KITE_ACCESS_TOKEN"]))
        self._kite = kite
        return kite

    def _instrument_cache_ttl_seconds(self) -> float:
        return float(self._cfg.get("KITE_INSTRUMENTS_CACHE_SECONDS", 21600))

    def _active_underlying_symbol(self) -> str:
        return str(self._profile.get("underlying_symbol") or self._profile.get("symbol") or "NIFTY").strip().upper()

    def _active_broker_exchange(self) -> str:
        return str(self._profile.get("broker_order_exchange") or "NFO").strip().upper()

    def resolve_future_tradingsymbol(self, _underlying: str, calendar_date: date) -> str | None:
        """Nearest active futures contract for the configured instrument profile."""
        try:
            underlying = self._active_underlying_symbol()
            rows = self.nfo_instrument_rows()
            candidates: list[dict[str, Any]] = []
            for row in rows:
                if str(row.get("name") or "").strip().upper() != underlying:
                    continue
                if str(row.get("instrument_type") or "").strip().upper() != "FUT":
                    continue
                expiry = row.get("expiry")
                if not isinstance(expiry, date) or expiry < calendar_date:
                    continue
                ts = str(row.get("tradingsymbol") or "").strip()
                if ts:
                    candidates.append(row)
            if not candidates:
                return None
            candidates.sort(key=lambda r: r.get("expiry") or date.max)
            return str(candidates[0].get("tradingsymbol") or "") or None
        except Exception:
            logger.exception("Kite futures symbol resolve failed")
            return None

    def nfo_instrument_rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        if not self.enabled():
            return []
        now = time.time()
        ttl = self._instrument_cache_ttl_seconds()
        if (
            force_refresh
            or self._nfo_rows is None
            or (now - self._nfo_loaded_at) > ttl
        ):
            self._nfo_rows = self._client().instruments(self._active_broker_exchange())
            self._nfo_loaded_at = now
        return list(self._nfo_rows or [])

    def fetch_positions_safe(self) -> tuple[dict[str, Any] | None, bool]:
        """Returns (payload, ok). ok False on transport/API failure when broker enabled."""
        if not self.enabled():
            return None, True
        timeout = float(self._cfg.get("KITE_HTTP_TIMEOUT", 15))
        try:
            return self._client().positions(), True
        except requests.Timeout:
            logger.warning("Kite positions() timed out after %ss (network or api.kite.trade slow)", timeout)
            return None, False
        except Exception:
            logger.exception("Kite positions() failed")
            return None, False

    def quote_last_price_inr(self, full_symbol: str) -> float | None:
        """Option/index last traded price from Kite quote (e.g. NFO:NIFTY25MAY24000CE)."""
        if not self.enabled():
            return None
        try:
            q = self._client().quote([full_symbol])
            row = q.get(full_symbol) if isinstance(q, dict) else None
            if not isinstance(row, dict):
                return None
            for key in ("last_price", "ltp"):
                raw = row.get(key)
                if raw is None:
                    continue
                try:
                    val = float(raw)
                except (TypeError, ValueError):
                    continue
                if val > 0:
                    return val
            return None
        except Exception:
            logger.exception("Kite quote LTP failed for %s", full_symbol)
            return None

    def quote_greeks(self, full_symbol: str) -> dict[str, float] | None:
        """full_symbol like NFO:NIFTY25MAY24000CE"""
        if not self.enabled():
            return None
        try:
            q = self._client().quote([full_symbol])
            row = q.get(full_symbol) if isinstance(q, dict) else None
            if not isinstance(row, dict):
                return None
            g = row.get("greeks")
            if not isinstance(g, dict):
                return None
            out: dict[str, float] = {}
            for k in ("delta", "gamma", "theta", "vega"):
                if k in g and g[k] is not None:
                    try:
                        out[k] = float(g[k])
                    except (TypeError, ValueError):
                        continue
            return out or None
        except Exception:
            logger.exception("Kite quote failed for %s", full_symbol)
            return None

    def positions_snapshot(self) -> dict[str, Any] | None:
        snap, _ok = self.fetch_positions_safe()
        return snap

    def day_positions_net_qty_by_symbol(self, snap: dict[str, Any] | None = None) -> dict[str, int]:
        """Net quantity from day positions (key = tradingsymbol)."""
        if snap is None:
            snap = self.positions_snapshot()
        if not snap or not isinstance(snap, dict):
            return {}
        day = snap.get("day") or []
        out: dict[str, int] = {}
        if not isinstance(day, list):
            return out
        for p in day:
            if not isinstance(p, dict):
                continue
            sym = p.get("tradingsymbol")
            qty = p.get("quantity")
            if sym is None or qty is None:
                continue
            try:
                out[str(sym)] = int(qty)
            except (TypeError, ValueError):
                continue
        return out

    def day_position_average_price(self, snap: dict[str, Any] | None, tradingsymbol: str) -> float | None:
        if not snap or not isinstance(snap, dict):
            return None
        day = snap.get("day") or []
        if not isinstance(day, list):
            return None
        for p in day:
            if not isinstance(p, dict):
                continue
            if p.get("tradingsymbol") != tradingsymbol:
                continue
            ap = p.get("average_price")
            if ap is None:
                return None
            try:
                return float(ap)
            except (TypeError, ValueError):
                return None
        return None

    def weighted_average_fill_price(self, order_id: str | None) -> float | None:
        """Cash-weighted average price from order_trades (entry/exit fills)."""
        if not order_id or self.dry_run() or str(order_id).startswith("dryrun"):
            return None
        if not self.enabled():
            return None
        try:
            trades = self._client().order_trades(str(order_id))
            if not isinstance(trades, list) or not trades:
                return None
            num = 0.0
            den = 0.0
            for t in trades:
                if not isinstance(t, dict):
                    continue
                qty = t.get("quantity") or t.get("filled_quantity")
                price = t.get("average_price") or t.get("price")
                if qty is None or price is None:
                    continue
                try:
                    qf = float(qty)
                    pf = float(price)
                except (TypeError, ValueError):
                    continue
                if qf == 0:
                    continue
                num += abs(qf) * pf
                den += abs(qf)
            return (num / den) if den > 0 else None
        except Exception:
            logger.exception("order_trades failed for order_id=%s", order_id)
            return None

    def select_nifty_option_version1(
        self,
        spot: float,
        side: str,
        tier: str,
        thresholds: GreeksThresholds,
        calendar_date: date,
        *,
        strike_step: int,
        skip_if_missing: bool,
    ) -> tuple[dict[str, float] | None, str | None, str]:
        """
        Walk ATM-first ladder (§12), quote Greeks, return first passing Bot Filter (+ optional gamma max).
        """
        if not self.enabled():
            return (
                (None, None, "greeks_skipped_kite_disabled")
                if skip_if_missing
                else (None, None, "kite_disabled")
            )

        rows = self.nfo_instrument_rows()
        underlying = self._active_underlying_symbol()
        expiry = nearest_option_expiry(rows, calendar_date, underlying_symbol=underlying)
        if expiry is None:
            msg = f"no_{underlying.lower()}_option_expiry"
            return (None, None, msg if not skip_if_missing else "greeks_skipped_" + msg)

        typ = "CE" if (side or "").upper() == "LONG" else "PE"
        ladder = strike_ladder_version1(side, float(spot), tier, int(strike_step))
        if not ladder:
            return (None, None, "invalid_side_for_strike_ladder")

        logger.info(
            "OPTION_SELECT_START | broker=%s | underlying=%s | side=%s | tier=%s | spot=%.2f | expiry=%s | strike_step=%s | ladder=%s",
            self.broker_name(),
            underlying,
            (side or "").upper(),
            (tier or "").upper(),
            float(spot),
            expiry.isoformat(),
            int(strike_step),
            [int(x) if float(x).is_integer() else x for x in ladder],
        )

        for strike in ladder:
            ts = find_tradingsymbol(
                rows,
                strike=strike,
                instrument_type=typ,
                expiry_d=expiry,
                underlying_symbol=underlying,
            )
            if not ts:
                logger.info(
                    "OPTION_SELECT_TRY | broker=%s | strike=%s | type=%s | result=no_matching_contract",
                    self.broker_name(),
                    int(strike) if float(strike).is_integer() else strike,
                    typ,
                )
                continue
            g = self.quote_greeks(f"{self._active_broker_exchange()}:{ts}")
            # Honor the caller's missing-Greeks policy. Kite used to force strict mode here,
            # which caused auto-selection to fail even when the rest of the strike lookup was valid.
            ok, detail = evaluate_greeks_gate(g, thresholds, skip_if_missing=skip_if_missing)
            logger.info(
                "OPTION_SELECT_TRY | broker=%s | strike=%s | tradingsymbol=%s | greeks=%s | gate=%s",
                self.broker_name(),
                int(strike) if float(strike).is_integer() else strike,
                ts,
                g,
                detail,
            )
            if ok:
                logger.info(
                    "OPTION_SELECT_OK | broker=%s | tradingsymbol=%s | strike=%s | gate=%s",
                    self.broker_name(),
                    ts,
                    int(strike) if float(strike).is_integer() else strike,
                    detail,
                )
                return g, ts, f"{ts}: {detail}"

        msg = "no_strike_passed_greeks"
        logger.warning(
            "OPTION_SELECT_FAIL | broker=%s | underlying=%s | side=%s | tier=%s | spot=%.2f | expiry=%s | strike_step=%s | ladder=%s | reason=%s",
            self.broker_name(),
            underlying,
            (side or "").upper(),
            (tier or "").upper(),
            float(spot),
            expiry.isoformat(),
            int(strike_step),
            [int(x) if float(x).is_integer() else x for x in ladder],
            msg,
        )
        if skip_if_missing:
            return None, None, "greeks_skipped_" + msg
        return None, None, msg

    def place_market_option_order(
        self,
        *,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        product: str,
    ) -> OrderResult:
        """
        transaction_type: BUY or SELL
        product: MIS or NRML (passed through to Kite).
        """
        if self.dry_run():
            fake = f"dryrun-{tradingsymbol}-{transaction_type}"
            logger.info("KITE_ORDER_DRY_RUN: would place %s %s qty=%s", transaction_type, tradingsymbol, quantity)
            return OrderResult(dry_run=True, order_id=fake, raw={"dry_run": True})

        if not self.enabled():
            logger.warning("Kite not configured; skipping live order")
            return OrderResult(dry_run=False, order_id=None, raw={"error": "kite_disabled"})

        kite = self._client()
        market_protection = int(self._cfg.get("KITE_MARKET_PROTECTION", -1))
        try:
            oid = kite.place_order(
                variety=kite.VARIETY_REGULAR,
                exchange=exchange,
                tradingsymbol=tradingsymbol,
                transaction_type=transaction_type,
                quantity=int(quantity),
                order_type=kite.ORDER_TYPE_MARKET,
                product=product,
                validity=kite.VALIDITY_DAY,
                market_protection=market_protection,
            )
            return OrderResult(dry_run=False, order_id=str(oid), raw={"order_id": oid})
        except Exception as e:
            logger.exception("place_order failed")
            return OrderResult(dry_run=False, order_id=None, raw={"error": str(e)})


def reconcile_db_vs_kite_open(session: Any, kite_qty_by_symbol: dict[str, int]) -> list[dict[str, Any]]:
    """Backward-compatible alias for broker-neutral reconcile."""
    return reconcile_db_vs_broker_open(session, kite_qty_by_symbol)


def approximate_day_unrealized_inr(positions_payload: dict[str, Any] | None) -> float:
    return _approx_unreal(positions_payload)
