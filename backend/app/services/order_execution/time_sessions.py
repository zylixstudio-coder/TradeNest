"""
Version 1 — time-of-day session gates and risk multipliers (IST).

NSE/BSE cash-style: 09:15–15:00 entries, force flat from 15:00.
MCX (GOLD / GOLD MINI): 09:00–23:25 entries, force flat from 23:25.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Any
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class MarketSession:
    market: str
    session_open: time
    session_close: time
    eod_exit: time
    eod_exit_label: str

    @property
    def opening_band_end(self) -> time:
        if self.market == "MCX":
            return time(12, 0)
        return time(11, 30)

    @property
    def midday_band_end(self) -> time:
        if self.market == "MCX":
            return time(18, 0)
        return time(14, 0)


NSE_SESSION = MarketSession(
    market="NSE",
    session_open=time(9, 15),
    session_close=time(15, 0),
    eod_exit=time(15, 0),
    eod_exit_label="15_00",
)
MCX_SESSION = MarketSession(
    market="MCX",
    session_open=time(9, 0),
    session_close=time(23, 25),
    eod_exit=time(23, 25),
    eod_exit_label="23_25",
)

_MARKET_SESSIONS: dict[str, MarketSession] = {
    "NSE": NSE_SESSION,
    "BSE": NSE_SESSION,
    "MCX": MCX_SESSION,
}


def normalize_market(market: str | None) -> str:
    key = str(market or "NSE").strip().upper()
    return key if key in _MARKET_SESSIONS else "NSE"


def resolve_market_session(market: str | None) -> MarketSession:
    return _MARKET_SESSIONS[normalize_market(market)]


def market_from_app_config(app_config: dict[str, Any] | None) -> str:
    if not app_config:
        return "NSE"
    profile = app_config.get("INSTRUMENT_PROFILE") or {}
    return normalize_market(profile.get("market"))


def session_allowed(
    local_dt: datetime,
    tz_name: str = "Asia/Kolkata",
    *,
    market: str = "NSE",
    allow_outside_session: bool = False,
) -> tuple[bool, str]:
    """Allow entries only within the instrument's regular session window."""
    if allow_outside_session:
        return True, "outside_session_allowed (V1_ALLOW_OUTSIDE_SESSION)"
    sess = resolve_market_session(market)
    tz = ZoneInfo(tz_name)
    wall = local_dt.astimezone(tz).time()
    if sess.session_open <= wall < sess.session_close:
        return True, f"within_regular_session_{sess.market.lower()}"
    return False, f"outside_regular_session_{sess.market.lower()}"


def time_risk_multiplier(
    local_dt: datetime,
    tz_name: str = "Asia/Kolkata",
    *,
    market: str = "NSE",
    allow_outside_session: bool = False,
) -> tuple[float, str]:
    sess = resolve_market_session(market)
    tz = ZoneInfo(tz_name)
    wall = local_dt.astimezone(tz).time()
    if sess.session_open <= wall < sess.opening_band_end:
        return 1.0, "opening"
    if sess.opening_band_end <= wall < sess.midday_band_end:
        return 0.7, "midday"
    if sess.midday_band_end <= wall < sess.session_close:
        return 0.85, "closing"
    if allow_outside_session:
        return 1.0, "sandbox_override"
    return 0.0, "outside_bands"


def past_session_end(
    now_utc: datetime,
    tz_name: str,
    *,
    market: str = "NSE",
) -> bool:
    """True when local wall clock is at or past the forced end-of-session exit time."""
    sess = resolve_market_session(market)
    local = now_utc.astimezone(ZoneInfo(tz_name))
    cutoff = local.replace(
        hour=sess.eod_exit.hour,
        minute=sess.eod_exit.minute,
        second=0,
        microsecond=0,
    )
    return local >= cutoff


def end_of_session_exit_reason(market: str = "NSE") -> str:
    sess = resolve_market_session(market)
    return f"end_of_session_{sess.eod_exit_label}"
