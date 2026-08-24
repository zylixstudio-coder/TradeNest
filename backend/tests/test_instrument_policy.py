import pytest

from app.instrument_policy import (
    filter_kite_instrument_tokens_csv,
    is_allowed_underlying,
    normalize_underlying_symbols,
)


def test_normalize_drops_banknifty():
    assert normalize_underlying_symbols(["NIFTY", "BANKNIFTY", "SENSEX", "nifty"]) == ["NIFTY", "SENSEX"]


def test_normalize_empty_defaults_nifty():
    assert normalize_underlying_symbols([]) == ["NIFTY"]
    assert normalize_underlying_symbols(["", "  "]) == ["NIFTY"]


def test_is_allowed():
    assert is_allowed_underlying("NIFTY") is True
    assert is_allowed_underlying("nifty") is True
    assert is_allowed_underlying("SENSEX") is True
    assert is_allowed_underlying("GOLD") is True
    assert is_allowed_underlying("GOLD MINI") is True
    assert is_allowed_underlying("BANKNIFTY") is False


def test_normalize_keeps_gold_mini():
    assert normalize_underlying_symbols(["GOLD MINI"]) == ["GOLD MINI"]


def test_filter_kite_tokens():
    raw = "NIFTY:256265,SENSEX:12345,GOLD MINI:99999,BANKNIFTY:260105"
    assert filter_kite_instrument_tokens_csv(raw) == "NIFTY:256265,SENSEX:12345,GOLD MINI:99999"


def test_warnings_on_strip():
    with pytest.warns(UserWarning, match="BANKNIFTY"):
        normalize_underlying_symbols(["BANKNIFTY"])
