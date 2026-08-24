"""DhanHQ v2 execution (sandbox https://sandbox.dhan.co/v2 or production)."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .broker_types import OrderResult
from .dhan_http import DhanApiError, DhanHttpClient
from .dhan_instruments import DhanInstrumentMaster
from .time_sessions import session_allowed
from .greeks_gate import GreeksThresholds, evaluate_greeks_gate
from .strike_resolver import (
    find_tradingsymbol,
    nearest_option_expiry,
    strike_ladder_version1,
)

logger = logging.getLogger(__name__)

DHAN_CSV_DEFAULT = "https://images.dhan.co/api-data/api-scrip-master-detailed.csv"


def kite_product_to_dhan(product: str) -> str:
    p = (product or "").strip().upper()
    if p == "MIS":
        return "INTRADAY"
    if p == "CNC":
        return "CNC"
    if p in ("INTRADAY", "MARGIN", "MTF", "CO", "BO"):
        return p
    return "INTRADAY"


def dhan_fno_drv_fields(inst: dict[str, Any]) -> dict[str, Any]:
    """Optional F&O fields some Dhan environments validate on POST /orders."""
    out: dict[str, Any] = {}
    opt = (inst.get("instrument_type") or "").upper()
    # Dhan derivative fields are for options. Sending them for FUTIDX can trigger DH-905.
    if opt not in ("CE", "PE"):
        return out
    expiry = inst.get("expiry")
    if expiry is not None:
        out["drvExpiryDate"] = expiry.isoformat() if hasattr(expiry, "isoformat") else str(expiry)
    if opt == "CE":
        out["drvOptionType"] = "CALL"
    elif opt == "PE":
        out["drvOptionType"] = "PUT"
    strike = inst.get("strike")
    if strike is not None:
        try:
            out["drvStrikePrice"] = float(strike)
        except (TypeError, ValueError):
            pass
    sym = inst.get("tradingsymbol")
    if sym:
        out["tradingSymbol"] = str(sym)
    return out


def contracts_for_dhan_order(
    *,
    quantity_from_orchestrator: int,
    index_lot_size: int,
    instrument_lot_size: int,
) -> int:
    """Map orchestrator qty (lots × INDEX_LOT_SIZE) to Dhan contracts (lots × scrip lot)."""
    qty = max(1, int(quantity_from_orchestrator))
    dhan_lot = max(1, int(instrument_lot_size))
    idx_lot = max(1, int(index_lot_size))
    if qty % idx_lot == 0:
        lots = max(1, qty // idx_lot)
        return lots * dhan_lot
    if qty % dhan_lot == 0:
        return qty
    lots = max(1, round(qty / dhan_lot))
    return lots * dhan_lot


def dhan_exchange_segment(exchange: str) -> str:
    ex = (exchange or "").strip().upper()
    if ex in ("NFO", "NSE_FNO"):
        return "NSE_FNO"
    if ex in ("BFO", "BSE_FNO"):
        return "BSE_FNO"
    if ex in ("MCX", "MCX_FNO"):
        return "MCX_FNO"
    if ex == "NSE":
        return "NSE_EQ"
    return "NSE_FNO"


def positions_to_kite_snapshot(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize Dhan GET /positions to Kite-like {day: [...]} for orchestrator."""
    day: list[dict[str, Any]] = []
    for p in rows:
        sym = p.get("tradingSymbol") or p.get("trading_symbol")
        if not sym:
            continue
        try:
            net = int(p.get("netQty") or 0)
        except (TypeError, ValueError):
            net = 0
        buy_avg = p.get("buyAvg")
        sell_avg = p.get("sellAvg")
        avg = buy_avg if net > 0 else sell_avg if net < 0 else buy_avg or sell_avg
        try:
            realized = float(p.get("realizedProfit") or 0)
            unreal = float(p.get("unrealizedProfit") or 0)
        except (TypeError, ValueError):
            realized, unreal = 0.0, 0.0
        day.append(
            {
                "tradingsymbol": str(sym),
                "quantity": net,
                "average_price": avg,
                "pnl": realized + unreal,
                "security_id": p.get("securityId"),
                "exchange_segment": p.get("exchangeSegment"),
            }
        )
    return {"day": day, "dhan_raw": rows}


class DhanExecutionService:
    @staticmethod
    def _order_status_payload(order_row: dict[str, Any] | None) -> dict[str, Any]:
        row = order_row or {}
        status = str(row.get("orderStatus") or row.get("order_status") or "").upper()
        reason = (
            row.get("omsErrorDescription")
            or row.get("omsErrorReason")
            or row.get("rejectReason")
            or row.get("errorMessage")
        )
        return {
            "order_status": status or None,
            "order_status_reason": str(reason) if reason else None,
            "order_status_payload": row or None,
        }

    """Broker adapter for DhanHQ — mirrors KiteExecutionService surface used by orchestrator."""

    def __init__(self, app_config: dict[str, Any]) -> None:
        self._cfg = app_config
        self._profile = app_config.get("INSTRUMENT_PROFILE") or {}
        self._http: DhanHttpClient | None = None
        exchange_id = str(self._profile.get("market") or "NSE").strip().upper()
        underlying = str(self._profile.get("symbol") or "NIFTY").strip().upper()
        backend_root = Path(__file__).resolve().parent.parent.parent
        cache_path = Path(
            app_config.get("DHAN_INSTRUMENTS_CACHE_PATH")
            or str(backend_root / "data" / "dhan_scrip_master.csv")
        )
        self._instruments = DhanInstrumentMaster(
            csv_url=str(app_config.get("DHAN_INSTRUMENTS_CSV_URL") or DHAN_CSV_DEFAULT),
            cache_path=cache_path,
            cache_ttl_seconds=float(app_config.get("DHAN_INSTRUMENTS_CACHE_SECONDS", 21600)),
            http_timeout=float(app_config.get("DHAN_HTTP_TIMEOUT", 60)),
            exchange_id=exchange_id,
            underlying_symbol=str(self._profile.get("underlying_symbol") or underlying),
        )

    def broker_name(self) -> str:
        return "dhan"

    def enabled(self) -> bool:
        return bool(self._cfg.get("DHAN_ACCESS_TOKEN") and self._cfg.get("DHAN_CLIENT_ID"))

    def dry_run(self) -> bool:
        return bool(self._cfg.get("DHAN_ORDER_DRY_RUN", True))

    def _client(self) -> DhanHttpClient:
        if self._http is not None:
            return self._http
        base = str(self._cfg.get("DHAN_API_BASE_URL") or "https://sandbox.dhan.co/v2").rstrip("/")
        self._http = DhanHttpClient(
            base_url=base,
            access_token=str(self._cfg["DHAN_ACCESS_TOKEN"]),
            client_id=str(self._cfg["DHAN_CLIENT_ID"]),
            timeout=float(self._cfg.get("DHAN_HTTP_TIMEOUT", 15)),
        )
        return self._http

    def fetch_profile_safe(self) -> tuple[dict[str, Any] | None, bool]:
        if not self.enabled():
            return None, True
        try:
            return self._client().get_profile(), True
        except Exception:
            logger.exception("Dhan profile() failed")
            return None, False

    def fetch_positions_safe(self) -> tuple[dict[str, Any] | None, bool]:
        if not self.enabled():
            return None, True
        try:
            rows = self._client().get_positions()
            return positions_to_kite_snapshot(rows), True
        except Exception:
            logger.exception("Dhan positions() failed")
            return None, False

    def positions_snapshot(self) -> dict[str, Any] | None:
        snap, _ = self.fetch_positions_safe()
        return snap

    def nfo_instrument_rows(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        try:
            return self._instruments.rows(force_refresh=force_refresh)
        except Exception:
            logger.exception("Dhan instrument master load failed")
            return []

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
            logger.exception("Dhan futures symbol resolve failed")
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
            order = self._client().get_order(str(order_id))
            atp = order.get("averageTradedPrice")
            if atp is not None:
                try:
                    v = float(atp)
                    if v > 0:
                        return v
                except (TypeError, ValueError):
                    pass
            trades = self._client().get_trades_for_order(str(order_id))
            num = den = 0.0
            for t in trades:
                qty = t.get("tradedQuantity") or t.get("quantity")
                price = t.get("tradedPrice") or t.get("price")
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
            logger.exception("Dhan fill price lookup failed order_id=%s", order_id)
            return None

    def quote_greeks(self, full_symbol: str) -> dict[str, float] | None:
        """Dhan market quote API has no Greeks — returns None (use V1_GREEKS_SKIP_IF_MISSING)."""
        _ = full_symbol
        return None

    def order_status_payload(self, order_id: str | None) -> dict[str, Any] | None:
        if not order_id or not self.enabled():
            return None
        try:
            row = self._client().get_order(str(order_id))
            status = str(row.get("orderStatus") or row.get("order_status") or "").upper()
            reason = (
                row.get("omsErrorDescription")
                or row.get("omsErrorReason")
                or row.get("rejectReason")
                or row.get("errorMessage")
            )
            return {
                "order_status": status or None,
                "order_status_reason": str(reason) if reason else None,
                "order_status_payload": row,
            }
        except Exception:
            logger.exception("Dhan order status lookup failed order_id=%s", order_id)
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
            msg = "dhan_instruments_unavailable"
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

    def place_market_option_order(
        self,
        *,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        product: str,
    ) -> OrderResult:
        txn = (transaction_type or "").upper()
        dhan_product = kite_product_to_dhan(
            str(self._cfg.get("DHAN_PRODUCT") or product or "INTRADAY")
        )
        seg = dhan_exchange_segment(exchange)

        if self.dry_run():
            fake = f"dryrun-{tradingsymbol}-{txn}"
            logger.info(
                "DHAN_ORDER_DRY_RUN: would place %s %s qty=%s product=%s seg=%s",
                txn,
                tradingsymbol,
                quantity,
                dhan_product,
                seg,
            )
            return OrderResult(dry_run=True, order_id=fake, raw={"dry_run": True})

        if not self.enabled():
            logger.warning("Dhan not configured; skipping live order")
            return OrderResult(dry_run=False, order_id=None, raw={"error": "dhan_disabled"})

        as_of = datetime.now(timezone.utc).date()
        inst = self._instruments.instrument_for_tradingsymbol(tradingsymbol, as_of=as_of)
        sec_id = str(inst.get("security_id") or "") if inst else ""
        if not sec_id:
            return OrderResult(
                dry_run=False,
                order_id=None,
                raw={"error": "security_id_not_found", "tradingsymbol": tradingsymbol},
            )

        dhan_lot = int(inst.get("lot_size") or 0) if inst else 0
        index_lot = int(self._cfg.get("INDEX_LOT_SIZE", 75))
        order_qty = (
            contracts_for_dhan_order(
                quantity_from_orchestrator=int(quantity),
                index_lot_size=index_lot,
                instrument_lot_size=dhan_lot,
            )
            if dhan_lot > 0
            else int(quantity)
        )

        corr = f"tb-{uuid.uuid4().hex[:12]}"
        body: dict[str, Any] = {
            "dhanClientId": str(self._cfg["DHAN_CLIENT_ID"]),
            "correlationId": corr,
            "transactionType": txn,
            "exchangeSegment": seg,
            "productType": dhan_product,
            "orderType": "MARKET",
            "validity": "DAY",
            "securityId": str(sec_id),
            "quantity": int(order_qty),
            "price": 0.0,
            "triggerPrice": 0.0,
            "afterMarketOrder": False,
        }
        tz_name = str(self._cfg.get("APP_TIMEZONE", "Asia/Kolkata"))
        allow_outside = str(self._cfg.get("V1_ALLOW_OUTSIDE_SESSION", "false")).lower() == "true"
        in_regular, _ = session_allowed(
            datetime.now(timezone.utc), tz_name, allow_outside_session=False
        )
        if not in_regular and allow_outside:
            body["afterMarketOrder"] = True
            body["amoTime"] = "OPEN"
        if inst:
            body.update(dhan_fno_drv_fields(inst))
        if int(quantity) != order_qty:
            logger.info(
                "Dhan order qty adjusted %s -> %s (index_lot=%s dhan_lot=%s symbol=%s)",
                quantity,
                order_qty,
                index_lot,
                dhan_lot,
                tradingsymbol,
            )
        try:
            resp = self._client().place_order(body)
            oid = resp.get("orderId") or resp.get("order_id")
            if oid:
                logger.info(
                    "✅ DHAN ORDER PLACED | txn=%s | symbol=%s | order_id=%s | qty=%s",
                    txn,
                    tradingsymbol,
                    oid,
                    order_qty,
                )
                # Briefly poll final state so users get quick reject reason in UI/logs.
                max_wait = float(self._cfg.get("DHAN_ORDER_STATUS_WAIT_SECONDS", 8))
                poll_every = float(self._cfg.get("DHAN_ORDER_STATUS_POLL_SECONDS", 1))
                deadline = time.monotonic() + max(0.0, max_wait)
                latest = self._order_status_payload(None)
                while time.monotonic() <= deadline:
                    order_row = self._client().get_order(str(oid))
                    latest = self._order_status_payload(order_row)
                    st = (latest.get("order_status") or "").upper()
                    if st in {"REJECTED", "CANCELLED", "TRADED", "FILLED", "COMPLETE"}:
                        break
                    if poll_every > 0:
                        time.sleep(poll_every)

                st = (latest.get("order_status") or "").upper()
                status_payload = latest.get("order_status_payload")
                status_payload = status_payload if isinstance(status_payload, dict) else {}
                actual_sym = str(status_payload.get("tradingSymbol") or "").strip()
                if actual_sym and actual_sym != str(tradingsymbol).strip():
                    logger.error(
                        "❌ DHAN ORDER STATUS SYMBOL MISMATCH | req=%s | got=%s | order_id=%s | status=%s",
                        tradingsymbol,
                        actual_sym,
                        oid,
                        st,
                    )
                    return OrderResult(
                        dry_run=False,
                        order_id=None,
                        raw={
                            "error": "order_status_symbol_mismatch",
                            "requested_tradingsymbol": str(tradingsymbol),
                            "actual_tradingsymbol": actual_sym,
                            "order_id": str(oid),
                            **latest,
                            "request": body,
                        },
                    )

                if st in {"REJECTED", "CANCELLED"}:
                    logger.error(
                        "❌ DHAN ORDER REJECTED | txn=%s | symbol=%s | order_id=%s | reason=%s",
                        txn,
                        tradingsymbol,
                        oid,
                        latest.get("order_status_reason"),
                    )
                    return OrderResult(
                        dry_run=False,
                        order_id=None,
                        raw={
                            "error": "order_rejected_after_submit",
                            "order_id": str(oid),
                            **latest,
                            "request": body,
                        },
                    )
                # Sandbox frequently keeps orders in non-final states or returns stale status payloads.
                # Avoid creating a DB-open position unless status is terminal success.
                base = str(self._cfg.get("DHAN_API_BASE_URL") or "").lower()
                if "sandbox.dhan.co" in base and st not in {"TRADED", "FILLED", "COMPLETE"}:
                    logger.warning(
                        "⚠️ DHAN ORDER UNCONFIRMED IN SANDBOX | txn=%s | symbol=%s | order_id=%s | status=%s",
                        txn,
                        tradingsymbol,
                        oid,
                        st or "UNKNOWN",
                    )
                    return OrderResult(
                        dry_run=False,
                        order_id=None,
                        raw={
                            "error": "order_unconfirmed_after_submit",
                            "order_id": str(oid),
                            **latest,
                            "request": body,
                        },
                    )
            else:
                logger.error(
                    "❌ DHAN ORDER FAILED (no order_id) | txn=%s | symbol=%s | qty=%s | resp=%s",
                    txn,
                    tradingsymbol,
                    order_qty,
                    resp,
                )
            return OrderResult(dry_run=False, order_id=str(oid) if oid else None, raw=resp)
        except DhanApiError as e:
            logger.error("❌ DHAN ORDER FAILED | txn=%s | symbol=%s | err=%s | body=%s", txn, tradingsymbol, e, body)
            return OrderResult(
                dry_run=False,
                order_id=None,
                raw={"error": str(e), "payload": e.payload, "request": body},
            )
        except Exception as e:
            logger.exception("❌ DHAN ORDER FAILED (exception) | txn=%s | symbol=%s", txn, tradingsymbol)
            return OrderResult(dry_run=False, order_id=None, raw={"error": str(e)})
