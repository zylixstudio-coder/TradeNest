#!/usr/bin/env python3
"""Place sandbox test orders on NSE_EQ vs NSE_FNO and print raw API responses."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import date
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend))

from app.config import Settings  # noqa: E402
from app.services.order_execution.dhan_execution import (  # noqa: E402
    DhanExecutionService,
    dhan_fno_drv_fields,
)
from app.services.order_execution.dhan_http import DhanApiError, DhanHttpClient  # noqa: E402


def _pretty(obj: object) -> str:
    return json.dumps(obj, indent=2, default=str)


def _place(client: DhanHttpClient, label: str, body: dict) -> None:
    print(f"\n{'=' * 72}")
    print(label)
    print(f"{'=' * 72}")
    print("Request body:")
    print(_pretty(body))
    try:
        resp = client.place_order(body)
        print("\nSUCCESS response:")
        print(_pretty(resp))
    except DhanApiError as e:
        print("\nERROR response:")
        print(f"  status: {e.status_code}")
        print(f"  message: {e}")
        print(f"  payload: {_pretty(e.payload)}")


def main() -> int:
    cfg = Settings().as_dict()
    svc = DhanExecutionService(cfg)
    if not svc.enabled():
        print("Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in backend/.env")
        return 1

    print(f"Base URL: {cfg.get('DHAN_API_BASE_URL')}")
    print(f"Client ID: {cfg.get('DHAN_CLIENT_ID')}")

    client = DhanHttpClient(
        base_url=str(cfg.get("DHAN_API_BASE_URL") or "https://sandbox.dhan.co/v2").rstrip("/"),
        access_token=str(cfg["DHAN_ACCESS_TOKEN"]),
        client_id=str(cfg["DHAN_CLIENT_ID"]),
        timeout=60.0,
    )
    try:
        profile = client.get_profile()
        print(f"Profile OK: {profile.get('activeSegment')}")
    except DhanApiError as e:
        print(f"Profile check skipped ({e}) — continuing with order tests...")

    # --- NSE_EQ: 1 share of TATASTEEL (cheap, liquid) ---
    eq_security_id = "3499"  # TATASTEEL NSE EQ
    eq_body = {
        "dhanClientId": str(cfg["DHAN_CLIENT_ID"]),
        "correlationId": f"eq-{uuid.uuid4().hex[:10]}",
        "transactionType": "BUY",
        "exchangeSegment": "NSE_EQ",
        "productType": "INTRADAY",
        "orderType": "MARKET",
        "validity": "DAY",
        "securityId": eq_security_id,
        "quantity": 1,
        "price": 0.0,
        "triggerPrice": 0.0,
        "afterMarketOrder": False,
    }
    _place(client, "TEST 1 — NSE_EQ (TATASTEEL, qty=1, INTRADAY)", eq_body)

    # --- NSE_FNO: user's manual NIFTY PE option ---
    opt_symbol = (
        (cfg.get("TRADE_OPTION_SYMBOL_PE") or "NIFTY-May2026-23650-PE").strip()
    )
    inst = svc._instruments.instrument_for_tradingsymbol(opt_symbol, as_of=date.today())
    if not inst:
        print(f"\nWARN: Could not resolve FNO instrument for {opt_symbol!r}")
        sec_id = "72166"
        inst = {
            "tradingsymbol": opt_symbol,
            "security_id": sec_id,
            "lot_size": 65,
            "instrument_type": "PE",
            "expiry": date(2026, 5, 26),
            "strike": 23650.0,
        }
    else:
        sec_id = str(inst["security_id"])
        print(f"\nResolved FNO: {opt_symbol} -> security_id={sec_id}, lot={inst.get('lot_size')}")

    fno_qty_lot = int(inst.get("lot_size") or 65)

    fno_body_minimal = {
        "dhanClientId": str(cfg["DHAN_CLIENT_ID"]),
        "correlationId": f"fno-min-{uuid.uuid4().hex[:10]}",
        "transactionType": "BUY",
        "exchangeSegment": "NSE_FNO",
        "productType": str(cfg.get("DHAN_PRODUCT") or "INTRADAY"),
        "orderType": "MARKET",
        "validity": "DAY",
        "securityId": sec_id,
        "quantity": fno_qty_lot,
        "price": 0.0,
        "triggerPrice": 0.0,
        "afterMarketOrder": False,
    }
    _place(
        client,
        f"TEST 2 — NSE_FNO minimal (no drv fields, qty={fno_qty_lot})",
        fno_body_minimal,
    )

    fno_body_full = dict(fno_body_minimal)
    fno_body_full["correlationId"] = f"fno-full-{uuid.uuid4().hex[:10]}"
    if inst:
        fno_body_full.update(dhan_fno_drv_fields(inst))
    _place(
        client,
        f"TEST 3 — NSE_FNO with drv fields (bot-style, qty={fno_qty_lot})",
        fno_body_full,
    )

    # Common DH-905 cause: qty=1 on FNO (must be lot multiple)
    fno_body_bad_qty = dict(fno_body_full)
    fno_body_bad_qty["correlationId"] = f"fno-bad-{uuid.uuid4().hex[:10]}"
    fno_body_bad_qty["quantity"] = 1
    _place(client, "TEST 4 — NSE_FNO qty=1 (known bad — reproduces DH-905?)", fno_body_bad_qty)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
