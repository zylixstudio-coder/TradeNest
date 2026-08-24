"""
Supported trading underlyings: NIFTY, SENSEX, GOLD, and GOLD MINI.

Set ``TRADING_INSTRUMENT=NIFTY``, ``TRADING_INSTRUMENT=SENSEX``, ``TRADING_INSTRUMENT=GOLD``, or ``TRADING_INSTRUMENT=GOLD MINI`` in .env to switch markets.
"""

from __future__ import annotations

import warnings
from typing import Iterable

from .instrument_profiles import INSTRUMENT_PROFILES, NIFTY_PROFILE, resolve_trading_instrument

ALLOWED_UNDERLYINGS: frozenset[str] = frozenset(INSTRUMENT_PROFILES.keys())
NIFTY50_UNDERLYING = NIFTY_PROFILE.symbol
SUPPORTED_INSTRUMENTS_LABEL = "NIFTY, SENSEX, GOLD, or GOLD MINI"


def is_allowed_underlying(symbol: str) -> bool:
    s = (symbol or "").strip().upper()
    return s in ALLOWED_UNDERLYINGS


def normalize_underlying_symbols(requested: Iterable[str]) -> list[str]:
    """
    Return a de-duplicated list of allowed symbols, order preserved.
    Unknown symbols are dropped with a warning. Empty input → active profile symbol.
    """
    dropped: list[str] = []
    out: list[str] = []
    seen: set[str] = set()
    for raw in requested:
        s = raw.strip().upper()
        if not s or s in seen:
            continue
        if s in ALLOWED_UNDERLYINGS:
            out.append(s)
            seen.add(s)
        else:
            dropped.append(s)
    if dropped:
        warnings.warn(
            f"Unsupported trading instrument(s) ignored ({SUPPORTED_INSTRUMENTS_LABEL} only): "
            + ", ".join(dropped),
            UserWarning,
            stacklevel=2,
        )
    if out:
        return out
    return [resolve_trading_instrument()]


def filter_kite_instrument_tokens_csv(raw: str) -> str:
    """Keep only allowed ``SYMBOL:token`` pairs from a comma-separated Kite token string."""
    parts: list[str] = []
    for pair in (raw or "").split(","):
        p = pair.strip()
        if not p or ":" not in p:
            continue
        sym = p.split(":", 1)[0].strip().upper()
        if sym in ALLOWED_UNDERLYINGS:
            parts.append(p)
    return ",".join(parts)
