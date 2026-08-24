import os

from app.config import Settings
from app.instrument_profiles import GOLD_MINI_PROFILE, GOLD_PROFILE, NIFTY_PROFILE, SENSEX_PROFILE, get_instrument_profile, resolve_trading_instrument
from app.instrument_policy import is_allowed_underlying, normalize_underlying_symbols
from app.services.order_execution.upstox_instruments import UpstoxInstrumentMaster
from datetime import date
from pathlib import Path


def test_resolve_trading_instrument_prefers_explicit_env():
    assert resolve_trading_instrument(trading_instrument="GOLD", symbols_csv="NIFTY") == "GOLD"
    assert resolve_trading_instrument(trading_instrument="GOLD MINI", symbols_csv="NIFTY") == "GOLD MINI"
    assert resolve_trading_instrument(trading_instrument="SENSEX", symbols_csv="NIFTY") == "SENSEX"
    assert resolve_trading_instrument(trading_instrument="", symbols_csv="GOLD") == "GOLD"


def test_gold_allowed():
    assert is_allowed_underlying("GOLD") is True
    assert normalize_underlying_symbols(["GOLD"]) == ["GOLD"]


def test_settings_apply_gold_profile(monkeypatch):
    monkeypatch.setenv("TRADING_INSTRUMENT", "GOLD")
    monkeypatch.delenv("SYMBOLS", raising=False)
    cfg = Settings().as_dict()
    assert cfg["TRADING_INSTRUMENT"] == "GOLD"
    assert cfg["SYMBOLS"] == ["GOLD"]
    assert cfg["TRADE_INSTRUMENT_MODE"] == "futures"
    assert cfg["INDEX_LOT_SIZE"] == GOLD_PROFILE.default_lot_size
    assert cfg["INSTRUMENT_BROKER_EXCHANGE"] == "MCX"
    assert cfg["KITE_INSTRUMENT_TOKENS"].startswith("GOLD:")


def test_settings_apply_gold_mini_profile(monkeypatch):
    monkeypatch.setenv("TRADING_INSTRUMENT", "GOLD MINI")
    monkeypatch.delenv("SYMBOLS", raising=False)
    monkeypatch.delenv("KITE_INSTRUMENT_TOKENS", raising=False)
    cfg = Settings().as_dict()
    assert cfg["TRADING_INSTRUMENT"] == "GOLD MINI"
    assert cfg["SYMBOLS"] == ["GOLD MINI"]
    assert cfg["TRADE_INSTRUMENT_MODE"] == "options"
    assert cfg["INDEX_LOT_SIZE"] == GOLD_MINI_PROFILE.default_lot_size
    assert cfg["INSTRUMENT_BROKER_EXCHANGE"] == "MCX"
    assert cfg["INSTRUMENT_PROFILE"]["underlying_symbol"] == "GOLDM"
    assert cfg["INSTRUMENT_PROFILE"]["upstox_options_segment"] == "NSE_COM"
    assert cfg["INSTRUMENT_PROFILE"]["upstox_futures_prefix"] == "GOLDM FUT"


def test_settings_apply_sensex_profile(monkeypatch):
    monkeypatch.setenv("TRADING_INSTRUMENT", "SENSEX")
    monkeypatch.delenv("SYMBOLS", raising=False)
    monkeypatch.setenv("KITE_INSTRUMENT_TOKENS", "SENSEX:12345")
    cfg = Settings().as_dict()
    assert cfg["TRADING_INSTRUMENT"] == "SENSEX"
    assert cfg["SYMBOLS"] == ["SENSEX"]
    assert cfg["TRADE_INSTRUMENT_MODE"] == "options"
    assert cfg["INDEX_LOT_SIZE"] == SENSEX_PROFILE.default_lot_size
    assert cfg["INSTRUMENT_BROKER_EXCHANGE"] == "BFO"
    assert cfg["KITE_INSTRUMENT_TOKENS"] == "SENSEX:12345"


def test_settings_nifty_unchanged_without_explicit_instrument(monkeypatch):
    monkeypatch.delenv("TRADING_INSTRUMENT", raising=False)
    monkeypatch.setenv("SYMBOLS", "NIFTY")
    monkeypatch.setenv("INDEX_LOT_SIZE", "65")
    cfg = Settings().as_dict()
    assert cfg["TRADING_INSTRUMENT"] == "NIFTY"
    assert cfg["SYMBOLS"] == ["NIFTY"]
    assert cfg["TRADE_INSTRUMENT_MODE"] == "options"
    assert cfg["INDEX_LOT_SIZE"] == 65


def test_settings_passes_max_exposure_pct(monkeypatch):
    monkeypatch.setenv("V1_MAX_EXPOSURE_PCT", "0.20")
    cfg = Settings().as_dict()
    assert cfg["V1_MAX_EXPOSURE_PCT"] == 0.20


def test_upstox_gold_futures_filter(tmp_path):
    master = UpstoxInstrumentMaster(
        json_url="",
        cache_path=Path(tmp_path / "empty.json.gz"),
        segment="MCX_FO",
        underlying_symbol="GOLD",
        futures_prefix="GOLD FUT",
    )
    row = {
        "segment": "MCX_FO",
        "name": "GOLD",
        "instrument_type": "FUT",
        "trading_symbol": "GOLD FUT 05 AUG 26",
        "instrument_key": "MCX_FO|466583",
        "expiry": "2026-08-05",
        "lot_size": 1,
    }
    norm = master._normalize_row(row)
    assert norm is not None
    assert norm["tradingsymbol"] == "GOLD FUT 05 AUG 26"
    assert master._normalize_row({**row, "trading_symbol": "GOLDM FUT 03 JUL 26"}) is None


def test_upstox_gold_mini_options_filter(tmp_path):
    master = UpstoxInstrumentMaster(
        json_url="",
        cache_path=Path(tmp_path / "empty.json.gz"),
        segment="NSE_COM",
        underlying_symbol="GOLDM",
        futures_prefix="",
    )
    row = {
        "segment": "NSE_COM",
        "underlying_symbol": "GOLDM",
        "name": "GOLDM",
        "instrument_type": "PE",
        "trading_symbol": "GOLDM 141500 PE 28 AUG 26",
        "instrument_key": "NSE_COM|127376",
        "expiry": "2026-08-28",
        "strike_price": 141500.0,
        "lot_size": 1,
    }
    norm = master._normalize_row(row)
    assert norm is not None
    assert norm["name"] == "GOLDM"
    assert norm["instrument_type"] == "PE"
    assert norm["strike"] == 141500.0
    assert norm["tradingsymbol"] == "GOLDM 141500 PE 28 AUG 26"
    assert master._normalize_row({**row, "underlying_symbol": "SILVERM", "name": "SILVERM"}) is None


def test_upstox_nearest_futures_tradingsymbol(tmp_path, monkeypatch):
    master = UpstoxInstrumentMaster(
        json_url="",
        cache_path=Path(tmp_path / "empty.json.gz"),
        segment="MCX_FO",
        underlying_symbol="GOLD",
        futures_prefix="GOLD FUT",
    )
    master._rows = [
        {
            "tradingsymbol": "GOLD FUT 05 AUG 26",
            "expiry": date(2026, 8, 5),
            "instrument_token": "MCX_FO|466583",
        },
        {
            "tradingsymbol": "GOLD FUT 05 OCT 26",
            "expiry": date(2026, 10, 5),
            "instrument_token": "MCX_FO|483079",
        },
    ]
    master._loaded_at = 1.0
    assert master.nearest_futures_tradingsymbol(as_of=date(2026, 6, 8)) == "GOLD FUT 05 AUG 26"
