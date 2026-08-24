from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from ...instrument_profiles import get_instrument_profile
from .base import CandleDataProvider
from .kite_provider import KiteDataProvider

_LOCAL_KITE_INSTRUMENTS_PATH = Path(__file__).resolve().parents[2] / "data" / "instruments.csv"


def _parse_instrument_token_map(value: str) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for pair in value.split(","):
        raw = pair.strip()
        if not raw:
            continue
        symbol, token = raw.split(":")
        mapping[symbol.strip()] = int(token.strip())
    return mapping


def _resolve_kite_token_from_local_master(
    symbol: str,
    *,
    profile: dict | None = None,
    as_of: date | None = None,
) -> int | None:
    key = (symbol or "").strip().upper()
    if not key:
        return None
    profile = profile or {}
    underlying = str(profile.get("underlying_symbol") or profile.get("symbol") or key).strip().upper()
    exchange = str(profile.get("market") or "NSE").strip().upper()
    if not _LOCAL_KITE_INSTRUMENTS_PATH.is_file():
        return None

    ref_date = as_of or date.today()
    best_token: int | None = None
    best_expiry: date | None = None
    fallback_token: int | None = None
    fallback_expiry: date | None = None

    with _LOCAL_KITE_INSTRUMENTS_PATH.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if str(row.get("exchange") or "").strip().upper() != exchange:
                continue
            if str(row.get("name") or "").strip().upper() != underlying:
                continue
            if str(row.get("instrument_type") or "").strip().upper() != "FUT":
                continue
            expiry_raw = str(row.get("expiry") or "").strip()
            try:
                expiry = date.fromisoformat(expiry_raw[:10])
            except ValueError:
                continue
            token_raw = str(row.get("instrument_token") or "").strip()
            try:
                token = int(token_raw)
            except ValueError:
                continue

            if expiry >= ref_date:
                if best_expiry is None or expiry < best_expiry:
                    best_expiry = expiry
                    best_token = token
            elif fallback_expiry is None or expiry > fallback_expiry:
                fallback_expiry = expiry
                fallback_token = token

    return best_token if best_token is not None else fallback_token


def _uses_rolling_futures_token(symbol: str) -> bool:
    try:
        return get_instrument_profile(symbol).trade_instrument_mode == "futures"
    except KeyError:
        return False


def _augment_missing_kite_tokens(config: dict, tokens: dict[str, int]) -> dict[str, int]:
    profile = config.get("INSTRUMENT_PROFILE") or {}
    symbols = config.get("SYMBOLS") or []
    as_of = config.get("_TOKEN_LOOKUP_DATE")
    if isinstance(symbols, str):
        symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
    else:
        symbol_list = [str(s).strip() for s in symbols if str(s).strip()]

    out = dict(tokens)
    for symbol in symbol_list:
        sym_profile = profile
        if _uses_rolling_futures_token(symbol):
            try:
                sym_profile = get_instrument_profile(symbol).as_dict()
            except KeyError:
                pass
        if symbol in out and not _uses_rolling_futures_token(symbol):
            continue
        resolved = _resolve_kite_token_from_local_master(symbol, profile=sym_profile, as_of=as_of)
        if resolved is not None:
            out[symbol] = resolved
    return out


def build_data_provider(config: dict) -> CandleDataProvider:
    """Market data via Kite historical candles only."""
    provider_name = config.get("DATA_PROVIDER", "kite").lower()
    if provider_name != "kite":
        raise ValueError(
            f"Unsupported DATA_PROVIDER={provider_name!r}. Use DATA_PROVIDER=kite "
            "(set KITE_API_KEY, KITE_ACCESS_TOKEN, KITE_INSTRUMENT_TOKENS)."
        )

    api_key = config.get("KITE_API_KEY")
    access_token = config.get("KITE_ACCESS_TOKEN")
    instrument_tokens_raw = config.get("KITE_INSTRUMENT_TOKENS", "")
    if not api_key or not access_token or not instrument_tokens_raw:
        raise ValueError(
            "Kite data provider requires KITE_API_KEY, KITE_ACCESS_TOKEN, and KITE_INSTRUMENT_TOKENS."
        )
    instrument_tokens = _augment_missing_kite_tokens(config, _parse_instrument_token_map(instrument_tokens_raw))
    return KiteDataProvider(
        api_key=api_key,
        access_token=access_token,
        instrument_tokens=instrument_tokens,
        app_timezone=config.get("APP_TIMEZONE", "Asia/Kolkata"),
    )
