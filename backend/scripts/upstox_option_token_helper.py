#!/usr/bin/env python3
"""Find Upstox NSE_FO option instrument keys and print a test order JSON body.

Usage (from backend/ with venv active):
  python scripts/upstox_option_token_helper.py
  python scripts/upstox_option_token_helper.py --underlying NIFTY --side CE --top 10
  python scripts/upstox_option_token_helper.py --underlying BANKNIFTY --side PE --index 2
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests

_backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend))

from app.config import Settings  # noqa: E402


@dataclass(frozen=True)
class OptionRow:
    instrument_key: str
    trading_symbol: str
    underlying: str
    side: str
    expiry: str
    strike: float
    lot_size: int


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Upstox NSE_FO option token helper")
    p.add_argument("--underlying", default="NIFTY", help="Underlying prefix match (default: NIFTY)")
    p.add_argument("--side", default="CE", choices=["CE", "PE"], help="Option side (CE/PE)")
    p.add_argument("--top", type=int, default=5, help="How many candidates to print (default: 5)")
    p.add_argument("--index", type=int, default=1, help="1-based candidate index for sample body (default: 1)")
    p.add_argument("--qty", type=int, default=0, help="Quantity for sample body (default: row lot size)")
    return p.parse_args()


def _load_records(url: str, timeout: float) -> list[dict[str, Any]]:
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    raw = r.content
    if url.lower().endswith(".gz"):
        raw = gzip.decompress(raw)
    payload = json.loads(raw.decode("utf-8"))
    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


def _to_option_row(row: dict[str, Any]) -> OptionRow | None:
    segment = str(row.get("segment") or "").upper()
    if "FO" not in segment:
        return None

    key = str(row.get("instrument_key") or row.get("instrument_token") or "").strip()
    sym = str(row.get("trading_symbol") or row.get("tradingsymbol") or "").strip()
    if not key or not sym:
        return None

    underlying = str(row.get("underlying_symbol") or row.get("name") or "").strip()
    opt_type = str(row.get("option_type") or row.get("instrument_type") or "").strip().upper()
    if opt_type not in {"CE", "PE"}:
        sym_u = sym.upper()
        if "CE" in sym_u:
            opt_type = "CE"
        elif "PE" in sym_u:
            opt_type = "PE"
        else:
            return None

    expiry_raw = row.get("expiry")
    expiry = ""
    if isinstance(expiry_raw, (int, float)):
        try:
            ts = float(expiry_raw)
            if ts > 10_000_000_000:  # likely milliseconds
                ts = ts / 1000.0
            expiry = datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        except (TypeError, ValueError, OSError):
            expiry = str(expiry_raw)
    else:
        expiry = str(expiry_raw or "")
        if expiry:
            expiry = expiry[:10]
    strike_raw = row.get("strike_price")
    if strike_raw is None:
        strike_raw = row.get("strike")
    try:
        strike = float(strike_raw) if strike_raw is not None else 0.0
    except (TypeError, ValueError):
        strike = 0.0

    lot_raw = row.get("minimum_lot")
    if lot_raw is None:
        lot_raw = row.get("lot_size")
    try:
        lot_size = int(float(lot_raw)) if lot_raw is not None else 1
    except (TypeError, ValueError):
        lot_size = 1

    return OptionRow(
        instrument_key=key,
        trading_symbol=sym,
        underlying=underlying,
        side=opt_type,
        expiry=expiry,
        strike=strike,
        lot_size=max(1, lot_size),
    )


def _filter_candidates(
    rows: list[OptionRow], *, underlying_prefix: str, side: str
) -> list[OptionRow]:
    pref = (underlying_prefix or "").strip().upper()
    side_u = side.upper()
    out = [
        r
        for r in rows
        if r.side == side_u and ((r.underlying or "").upper().startswith(pref) if pref else True)
    ]
    out.sort(key=lambda r: (r.expiry or "9999-12-31", r.strike, r.trading_symbol))
    return out


def _sample_body(row: OptionRow, qty: int) -> dict[str, Any]:
    return {
        "quantity": int(qty) if qty > 0 else int(row.lot_size),
        "product": "D",
        "validity": "DAY",
        "price": 0,
        "tag": f"tb_{date.today().isoformat()}",
        "instrument_token": row.instrument_key,
        "order_type": "MARKET",
        "transaction_type": "BUY",
        "disclosed_quantity": 0,
        "trigger_price": 0,
        "is_amo": False,
        "slice": False,
        "market_protection": -1,
    }


def main() -> int:
    args = _parse_args()
    cfg = Settings().as_dict()
    url = str(
        cfg.get("UPSTOX_INSTRUMENTS_JSON_URL")
        or "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz"
    )
    timeout = float(cfg.get("UPSTOX_HTTP_TIMEOUT") or 15)
    print(f"Downloading instruments from: {url}")

    try:
        raw = _load_records(url, timeout=timeout)
    except Exception as e:
        print(f"ERROR: failed to load instruments: {e}")
        return 1

    normalized = [r for r in (_to_option_row(x) for x in raw) if r is not None]
    print(f"Total instrument rows: {len(raw)}")
    print(f"Total option rows (FO): {len(normalized)}")

    cands = _filter_candidates(normalized, underlying_prefix=args.underlying, side=args.side)
    print(f"Matched rows for {args.underlying} {args.side}: {len(cands)}")
    if not cands:
        print("\nNo candidates matched. Try:")
        print("  --underlying NIFTY")
        print("  --underlying BANKNIFTY")
        print("  --underlying FINNIFTY")
        return 2

    top_n = max(1, int(args.top))
    print("\nTop candidates:")
    for i, row in enumerate(cands[:top_n], start=1):
        print(
            f"{i:>2}. key={row.instrument_key} | sym={row.trading_symbol} | "
            f"exp={row.expiry} | strike={row.strike:g} | lot={row.lot_size}"
        )

    idx = max(1, int(args.index)) - 1
    if idx >= len(cands):
        idx = 0
    chosen = cands[idx]
    body = _sample_body(chosen, qty=int(args.qty))

    print("\nSelected candidate for order body:")
    print(
        f"key={chosen.instrument_key} | sym={chosen.trading_symbol} | "
        f"exp={chosen.expiry} | strike={chosen.strike:g} | lot={chosen.lot_size}"
    )
    print("\nPaste this JSON as request body:")
    print(json.dumps(body, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
