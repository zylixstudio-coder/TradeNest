"""Upstox execution adapter (sandbox/live) compatible with broker service contract."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .broker_types import OrderResult
from .greeks_gate import GreeksThresholds, evaluate_greeks_gate
from .strike_resolver import (
    find_tradingsymbol,
    nearest_option_expiry,
    strike_ladder_version1,
)
from .upstox_http import UpstoxApiError, UpstoxHttpClient
from .upstox_instruments import UpstoxInstrumentMaster

logger = logging.getLogger(__name__)

UPSTOX_INSTRUMENTS_DEFAULT = "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz"


def kite_product_to_upstox(product: str) -> str:
    p = (product or "").strip().upper()
    if p == "MIS":
        return "D"
    if p == "CNC":
        return "I"
    if p in {"I", "D", "CO", "MTF"}:
        return p
    return "D"


def positions_to_kite_snapshot(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize Upstox positions to Kite-like {day: [...]} for orchestrator code."""
    day: list[dict[str, Any]] = []
    for p in rows:
        sym = p.get("trading_symbol") or p.get("tradingsymbol")
        if not sym:
            continue
        try:
            net = int(p.get("quantity") or 0)
        except (TypeError, ValueError):
            net = 0
        avg = p.get("average_price")
        try:
            pnl = float(p.get("pnl") or 0.0)
        except (TypeError, ValueError):
            pnl = 0.0
        day.append(
            {
                "tradingsymbol": str(sym),
                "quantity": net,
                "average_price": avg,
                "pnl": pnl,
                "instrument_token": p.get("instrument_token"),
                "exchange": p.get("exchange"),
            }
        )
    return {"day": day, "upstox_raw": rows}


class UpstoxExecutionService:
    def __init__(self, app_config: dict[str, Any]) -> None:
        self._cfg = app_config
        self._profile = app_config.get("INSTRUMENT_PROFILE") or {}
        self._http: UpstoxHttpClient | None = None
        backend_root = Path(__file__).resolve().parent.parent.parent
        cache_path = Path(
            app_config.get("UPSTOX_INSTRUMENTS_CACHE_PATH")
            or str(backend_root / "data" / "upstox_instruments.json.gz")
        )
        profile = app_config.get("INSTRUMENT_PROFILE") or {}
        instrument_mode = str(app_config.get("TRADE_INSTRUMENT_MODE") or "").strip().lower()
        segment = str(profile.get("upstox_segment") or "NSE_FO")
        futures_prefix = str(profile.get("upstox_futures_prefix") or "")
        if instrument_mode == "options":
            segment = str(profile.get("upstox_options_segment") or segment)
            futures_prefix = ""
        self._instruments = UpstoxInstrumentMaster(
            json_url=str(app_config.get("UPSTOX_INSTRUMENTS_JSON_URL") or UPSTOX_INSTRUMENTS_DEFAULT),
            cache_path=cache_path,
            cache_ttl_seconds=float(app_config.get("UPSTOX_INSTRUMENTS_CACHE_SECONDS", 21600)),
            http_timeout=float(app_config.get("UPSTOX_HTTP_TIMEOUT", 30)),
            segment=segment,
            underlying_symbol=str(profile.get("underlying_symbol") or profile.get("symbol") or "NIFTY"),
            futures_prefix=futures_prefix,
        )

    def _active_underlying_symbol(self) -> str:
        return str(self._profile.get("underlying_symbol") or self._profile.get("symbol") or "NIFTY").strip().upper()

    def _active_broker_exchange(self) -> str:
        return str(self._profile.get("broker_order_exchange") or "NFO").strip().upper()

    def broker_name(self) -> str:
        return "upstox"

    def enabled(self) -> bool:
        return bool(self._cfg.get("UPSTOX_ACCESS_TOKEN") and self._cfg.get("UPSTOX_API_KEY"))

    def dry_run(self) -> bool:
        return bool(self._cfg.get("UPSTOX_ORDER_DRY_RUN", True))

    def _client(self) -> UpstoxHttpClient:
        if self._http is not None:
            return self._http
        self._http = UpstoxHttpClient(
            base_url=str(self._cfg.get("UPSTOX_BASE_URL") or "https://api.upstox.com/v2"),
            hft_base_url=str(self._cfg.get("UPSTOX_HFT_BASE_URL") or "https://api-hft.upstox.com/v3"),
            access_token=str(self._cfg.get("UPSTOX_ACCESS_TOKEN") or ""),
            timeout=float(self._cfg.get("UPSTOX_HTTP_TIMEOUT", 15)),
            algo_name=str(self._cfg.get("UPSTOX_ALGO_NAME") or ""),
        )
        return self._http

    def fetch_profile_safe(self) -> tuple[dict[str, Any] | None, bool]:
        if not self.enabled():
            return None, True
        try:
            return self._client().get_profile(), True
        except Exception:
            logger.exception("Upstox profile() failed")
            return None, False

    def fetch_positions_safe(self) -> tuple[dict[str, Any] | None, bool]:
        if not self.enabled():
            return None, True
        try:
            rows = self._client().get_positions()
            return positions_to_kite_snapshot(rows), True
        except UpstoxApiError as e:
            # Sandbox currently focuses on order APIs; portfolio endpoints may be unavailable.
            base = str(self._cfg.get("UPSTOX_BASE_URL") or "").lower()
            if "api-sandbox.upstox.com" in base and (e.status_code or 0) >= 400:
                logger.warning(
                    "Upstox sandbox positions unavailable (status=%s); continuing with empty snapshot",
                    e.status_code,
                )
                return {"day": [], "upstox_raw": [], "positions_unavailable": True}, True
            logger.exception("Upstox positions() failed")
            return None, False
        except Exception:
            logger.exception("Upstox positions() failed")
            return None, False

    def positions_snapshot(self) -> dict[str, Any] | None:
        snap, _ = self.fetch_positions_safe()
        return snap

    def nfo_instrument_rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        try:
            return self._instruments.rows(force_refresh=force_refresh)
        except Exception:
            logger.exception("Upstox instrument master load failed")
            return []

    def resolve_future_tradingsymbol(self, _underlying: str, calendar_date: date) -> str | None:
        """Nearest futures tradingsymbol for the active instrument profile (e.g. GOLD FUT)."""
        try:
            return self._instruments.nearest_futures_tradingsymbol(as_of=calendar_date)
        except Exception:
            logger.exception("Upstox futures symbol resolve failed")
            return None

    def day_positions_net_qty_by_symbol(self, snap: dict[str, Any] | None = None) -> dict[str, int]:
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
        if not order_id or self.dry_run() or str(order_id).startswith("dryrun"):
            return None
        if not self.enabled():
            return None
        try:
            od = self._client().get_order_details(str(order_id))
            ap = od.get("average_price")
            if ap is not None:
                try:
                    v = float(ap)
                    if v > 0:
                        return v
                except (TypeError, ValueError):
                    pass
            try:
                filled_qty = int(od.get("filled_quantity") or 0)
            except (TypeError, ValueError):
                filled_qty = 0
            status = str(od.get("status") or "").strip().lower()
            if filled_qty <= 0 and status in {"open pending", "pending", "rejected", "cancelled", "canceled"}:
                logger.info(
                    "Upstox order has no fill price yet | order_id=%s | status=%s | filled_quantity=%s",
                    order_id,
                    status or "unknown",
                    filled_qty,
                )
                return None
            trades = self._client().get_order_trades(str(order_id))
            num = den = 0.0
            for t in trades:
                qty = t.get("quantity")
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
            logger.exception("Upstox fill price lookup failed order_id=%s", order_id)
            return None

    def quote_greeks(self, full_symbol: str) -> dict[str, float] | None:
        _ = full_symbol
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
        rows = self.nfo_instrument_rows()
        if not rows:
            msg = "upstox_instruments_unavailable"
            return (None, None, msg if not skip_if_missing else "greeks_skipped_" + msg)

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
            ok, detail = evaluate_greeks_gate(g, thresholds, skip_if_missing=True)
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

    def order_status_payload(self, order_id: str | None) -> dict[str, Any] | None:
        if not order_id or not self.enabled():
            return None
        try:
            row = self._client().get_order_details(str(order_id))
            status = str(row.get("status") or "").upper()
            reason = row.get("status_message") or row.get("status_message_raw")
            return {
                "order_status": status or None,
                "order_status_reason": str(reason) if reason else None,
                "order_status_payload": row,
            }
        except Exception:
            logger.exception("Upstox order status lookup failed order_id=%s", order_id)
            return None

    def place_market_option_order(
        self,
        *,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        product: str,
    ) -> OrderResult:
        _ = exchange
        txn = (transaction_type or "").strip().upper()
        upstox_product = kite_product_to_upstox(
            str(self._cfg.get("UPSTOX_PRODUCT") or product or "D")
        )
        validity = str(self._cfg.get("UPSTOX_VALIDITY") or "DAY").strip().upper()
        slice_orders = bool(self._cfg.get("UPSTOX_SLICE_ORDERS", False))
        market_protection = int(self._cfg.get("UPSTOX_MARKET_PROTECTION", -1))
        qty = max(1, int(quantity))

        if self.dry_run():
            fake = f"dryrun-{tradingsymbol}-{txn}"
            logger.info(
                "UPSTOX_ORDER_DRY_RUN: would place %s %s qty=%s product=%s",
                txn,
                tradingsymbol,
                qty,
                upstox_product,
            )
            return OrderResult(dry_run=True, order_id=fake, raw={"dry_run": True})

        if not self.enabled():
            logger.warning("Upstox not configured; skipping live order")
            return OrderResult(dry_run=False, order_id=None, raw={"error": "upstox_disabled"})

        inst = self._instruments.instrument_for_tradingsymbol(
            tradingsymbol,
            as_of=datetime.now(timezone.utc).date(),
        )
        token = str((inst or {}).get("instrument_token") or "").strip()
        if not token:
            return OrderResult(
                dry_run=False,
                order_id=None,
                raw={"error": "instrument_token_not_found", "tradingsymbol": tradingsymbol},
            )

        tag = f"tb-{uuid.uuid4().hex[:12]}"
        body: dict[str, Any] = {
            "quantity": qty,
            "product": upstox_product,
            "validity": validity,
            "price": 0,
            "tag": tag,
            "instrument_token": token,
            "order_type": "MARKET",
            "transaction_type": txn,
            "disclosed_quantity": 0,
            "trigger_price": 0,
            "is_amo": False,
            "slice": slice_orders,
            "market_protection": market_protection,
        }

        try:
            resp = self._client().place_order_v3(body)
            data = resp.get("data") if isinstance(resp, dict) else None
            order_ids = data.get("order_ids") if isinstance(data, dict) else None
            order_id: str | None = None
            if isinstance(order_ids, list) and order_ids:
                # For sliced orders, use the first returned order for downstream status/fill lookups.
                order_id = str(order_ids[0])
            elif isinstance(data, dict) and data.get("order_id"):
                order_id = str(data.get("order_id"))
            if not order_id:
                logger.error(
                    "UPSTOX ORDER FAILED (no order_id) | txn=%s | symbol=%s | qty=%s | resp=%s",
                    txn,
                    tradingsymbol,
                    qty,
                    resp,
                )
            return OrderResult(dry_run=False, order_id=order_id, raw=resp if isinstance(resp, dict) else {"raw": resp})
        except UpstoxApiError as e:
            logger.error(
                "UPSTOX ORDER FAILED | txn=%s | symbol=%s | err=%s | body=%s",
                txn,
                tradingsymbol,
                e,
                body,
            )
            return OrderResult(
                dry_run=False,
                order_id=None,
                raw={"error": str(e), "payload": e.payload, "request": body},
            )
        except Exception as e:
            logger.exception("UPSTOX ORDER FAILED (exception) | txn=%s | symbol=%s", txn, tradingsymbol)
            return OrderResult(dry_run=False, order_id=None, raw={"error": str(e)})
