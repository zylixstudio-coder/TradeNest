"""Trading instrument profiles — switch market via TRADING_INSTRUMENT in .env."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class InstrumentProfile:
    symbol: str
    label: str
    market: str
    trade_instrument_mode: str
    default_lot_size: int
    kite_instrument_token: int | None
    upstox_segment: str
    upstox_futures_prefix: str
    broker_order_exchange: str
    underlying_symbol: str | None = None
    strike_step: int = 50
    default_allow_outside_session: bool = False
    upstox_options_segment: str | None = None

    def as_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "label": self.label,
            "market": self.market,
            "trade_instrument_mode": self.trade_instrument_mode,
            "default_lot_size": self.default_lot_size,
            "kite_instrument_token": self.kite_instrument_token,
            "upstox_segment": self.upstox_segment,
            "upstox_options_segment": self.upstox_options_segment or self.upstox_segment,
            "upstox_futures_prefix": self.upstox_futures_prefix,
            "broker_order_exchange": self.broker_order_exchange,
            "underlying_symbol": self.underlying_symbol or self.symbol,
            "strike_step": self.strike_step,
            "default_allow_outside_session": self.default_allow_outside_session,
        }


NIFTY_PROFILE = InstrumentProfile(
    symbol="NIFTY",
    label="Nifty 50 index",
    market="NSE",
    trade_instrument_mode="options",
    default_lot_size=65,
    kite_instrument_token=256265,
    upstox_segment="NSE_FO",
    upstox_futures_prefix="",
    broker_order_exchange="NFO",
    strike_step=50,
    default_allow_outside_session=False,
)

SENSEX_PROFILE = InstrumentProfile(
    symbol="SENSEX",
    label="BSE Sensex index",
    market="BSE",
    trade_instrument_mode="options",
    default_lot_size=20,
    kite_instrument_token=None,
    upstox_segment="BSE_FO",
    upstox_futures_prefix="",
    broker_order_exchange="BFO",
    strike_step=100,
    default_allow_outside_session=False,
)

# Main MCX GOLD futures (1 kg). Kite token is near-month; refresh when contract rolls.
GOLD_PROFILE = InstrumentProfile(
    symbol="GOLD",
    label="MCX Gold futures",
    market="MCX",
    trade_instrument_mode="futures",
    default_lot_size=1,
    kite_instrument_token=119445255,
    upstox_segment="MCX_FO",
    upstox_futures_prefix="GOLD FUT",
    broker_order_exchange="MCX",
    strike_step=100,
    default_allow_outside_session=False,
)

GOLD_MINI_PROFILE = InstrumentProfile(
    symbol="GOLD MINI",
    label="MCX Gold Mini options",
    market="MCX",
    trade_instrument_mode="options",
    default_lot_size=1,
    kite_instrument_token=None,
    upstox_segment="MCX_FO",
    upstox_options_segment="NSE_COM",
    upstox_futures_prefix="GOLDM FUT",
    broker_order_exchange="MCX",
    underlying_symbol="GOLDM",
    strike_step=500,
    default_allow_outside_session=False,
)

INSTRUMENT_PROFILES: dict[str, InstrumentProfile] = {
    NIFTY_PROFILE.symbol: NIFTY_PROFILE,
    SENSEX_PROFILE.symbol: SENSEX_PROFILE,
    GOLD_PROFILE.symbol: GOLD_PROFILE,
    GOLD_MINI_PROFILE.symbol: GOLD_MINI_PROFILE,
}


def resolve_trading_instrument(*, trading_instrument: str = "", symbols_csv: str = "") -> str:
    key = (trading_instrument or "").strip().upper()
    if key in INSTRUMENT_PROFILES:
        return key
    for part in (symbols_csv or "").split(","):
        s = part.strip().upper()
        if s in INSTRUMENT_PROFILES:
            return s
    return NIFTY_PROFILE.symbol


def get_instrument_profile(symbol: str) -> InstrumentProfile:
    key = (symbol or "").strip().upper()
    return INSTRUMENT_PROFILES.get(key, NIFTY_PROFILE)


def env_or_profile(env_key: str, profile_value: str | int | bool | None) -> str | int | bool | None:
    """Use explicit .env value when set; otherwise fall back to profile default."""
    if env_key in os.environ and str(os.environ.get(env_key, "")).strip() != "":
        return None
    return profile_value
