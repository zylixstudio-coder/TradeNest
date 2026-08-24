"""Version 1 §12 — ATM-first strike ladder for index options (closed-bar spot)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any


def atm_strike(spot: float, strike_step: int) -> float:
    step = int(strike_step)
    if step <= 0:
        raise ValueError("strike_step must be positive")
    return float(int(round(spot / step)) * step)


def strike_ladder_version1(side: str, spot: float, tier: str, strike_step: int) -> list[float]:
    """
    Prefer ATM; Tier 1 allows one-step ITM first (strong trend); then ATM; then one-step OTM.
    Tier 1 adds one extra nearby fallback strike one more step away from ATM.
    """
    atm = atm_strike(spot, strike_step)
    step = float(strike_step)
    s = (side or "").upper()
    t = (tier or "").upper()

    if s == "LONG":
        itm = atm - step
        otm = atm + step
        if t == "TIER_1":
            return [itm, atm, otm, otm + step]
        return [atm, otm]

    if s == "SHORT":
        # PE: ITM strike above spot / ATM
        itm = atm + step
        otm = atm - step
        if t == "TIER_1":
            return [itm, atm, otm, otm - step]
        return [atm, otm]

    return []


def parse_kite_expiry(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            return None
    return None


def nearest_option_expiry(
    instruments: list[dict[str, Any]],
    today: date,
    *,
    underlying_symbol: str = "NIFTY",
) -> date | None:
    dates: set[date] = set()
    underlying = (underlying_symbol or "").strip().upper()
    for row in instruments:
        if row.get("name") != underlying:
            continue
        if row.get("instrument_type") not in ("CE", "PE"):
            continue
        d = parse_kite_expiry(row.get("expiry"))
        if d is not None and d >= today:
            dates.add(d)
    return min(dates) if dates else None


def nearest_nifty_option_expiry(instruments: list[dict[str, Any]], today: date) -> date | None:
    return nearest_option_expiry(instruments, today, underlying_symbol="NIFTY")


def find_tradingsymbol(
    instruments: list[dict[str, Any]],
    *,
    strike: float,
    instrument_type: str,
    expiry_d: date,
    underlying_symbol: str = "NIFTY",
) -> str | None:
    it = (instrument_type or "").upper()
    underlying = (underlying_symbol or "").strip().upper()
    for row in instruments:
        if row.get("name") != underlying:
            continue
        if row.get("instrument_type") != it:
            continue
        if parse_kite_expiry(row.get("expiry")) != expiry_d:
            continue
        try:
            sk = float(row.get("strike") or 0)
        except (TypeError, ValueError):
            continue
        if abs(sk - strike) < 1e-6:
            ts = row.get("tradingsymbol")
            if ts:
                return str(ts)
    return None
