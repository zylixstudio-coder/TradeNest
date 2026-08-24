from datetime import date
from pathlib import Path

from app.services.order_execution.upstox_instruments import UpstoxInstrumentMaster


def test_normalize_option_row_parses_upstox_epoch_millisecond_expiry(tmp_path):
    master = UpstoxInstrumentMaster(
        json_url="",
        cache_path=Path(tmp_path / "empty.json.gz"),
        segment="NSE_FO",
        underlying_symbol="NIFTY",
    )
    row = master._normalize_row(
        {
            "segment": "NSE_FO",
            "underlying_symbol": "NIFTY",
            "instrument_type": "CE",
            "trading_symbol": "NIFTY 24050 CE 26 MAY 26",
            "instrument_key": "NSE_FO|38406",
            "strike_price": 24050,
            "expiry": 1779820199000,
            "lot_size": 65,
        }
    )

    assert row is not None
    assert row["instrument_token"] == "NSE_FO|38406"
    assert row["expiry"] == date(2026, 5, 26)
    assert row["lot_size"] == 65


def test_normalize_mcx_gold_mini_future_row(tmp_path):
    master = UpstoxInstrumentMaster(
        json_url="",
        cache_path=Path(tmp_path / "empty.json.gz"),
        segment="MCX_FO",
        underlying_symbol="GOLDM",
        futures_prefix="GOLDM FUT",
    )
    row = master._normalize_row(
        {
            "segment": "MCX_FO",
            "underlying_symbol": "GOLDM",
            "instrument_type": "FUT",
            "trading_symbol": "GOLDM FUT 05 AUG 26",
            "instrument_key": "MCX_FO|466583",
            "expiry": "2026-08-05",
            "lot_size": 1,
        }
    )

    assert row is not None
    assert row["instrument_token"] == "MCX_FO|466583"
    assert row["expiry"] == date(2026, 8, 5)
    assert row["lot_size"] == 1
