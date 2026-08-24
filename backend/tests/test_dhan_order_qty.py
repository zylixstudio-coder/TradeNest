import time
from datetime import date

from app.services.order_execution.dhan_execution import DhanExecutionService, contracts_for_dhan_order, dhan_exchange_segment, dhan_fno_drv_fields
from app.services.order_execution.dhan_instruments import (
    DhanInstrumentMaster,
    load_nifty_nfo_rows_from_csv_text,
)

HEADER = (
    "EXCH_ID,SEGMENT,SECURITY_ID,ISIN,INSTRUMENT,UNDERLYING_SECURITY_ID,"
    "UNDERLYING_SYMBOL,SYMBOL_NAME,DISPLAY_NAME,INSTRUMENT_TYPE,SERIES,LOT_SIZE,"
    "SM_EXPIRY_DATE,STRIKE_PRICE,OPTION_TYPE,TICK_SIZE,EXPIRY_FLAG\n"
)

ROW_WEEK = (
    "NSE,D,51365,NA,OPTIDX,26000,NIFTY,NIFTY-May2026-23650-PE,"
    "NIFTY 19 MAY 23650 PUT,OP,NA,65.0,2026-05-19,23650.00000,PE,5.0000,W\n"
)
ROW_MONTH = (
    "NSE,D,72166,NA,OPTIDX,26000,NIFTY,NIFTY-May2026-23650-PE,"
    "NIFTY 26 MAY 23650 PUT,OP,NA,65.0,2026-05-26,23650.00000,PE,5.0000,M\n"
)


def test_contracts_for_dhan_order_remaps_index_lot_to_scrip_lot():
    # 4 lots × 75 (Kite INDEX_LOT_SIZE) → 4 × 65 (Dhan scrip lot)
    assert (
        contracts_for_dhan_order(
            quantity_from_orchestrator=300,
            index_lot_size=75,
            instrument_lot_size=65,
        )
        == 260
    )


def test_dhan_fno_drv_fields_from_instrument():
    drv = dhan_fno_drv_fields(
        {
            "tradingsymbol": "NIFTY-May2026-23650-PE",
            "instrument_type": "PE",
            "expiry": date(2026, 5, 19),
            "strike": 23650.0,
        }
    )
    assert drv["drvOptionType"] == "PUT"
    assert drv["drvStrikePrice"] == 23650.0
    assert drv["drvExpiryDate"] == "2026-05-19"
    assert drv["tradingSymbol"] == "NIFTY-May2026-23650-PE"


def test_instrument_for_tradingsymbol_picks_expiry_on_as_of():
    master = DhanInstrumentMaster(
        csv_url="http://unused",
        cache_path=__import__("pathlib").Path("/tmp/unused_dhan_test.csv"),
        cache_ttl_seconds=3600,
    )
    master._rows = load_nifty_nfo_rows_from_csv_text(HEADER + ROW_WEEK + ROW_MONTH)
    master._loaded_at = time.time()
    row = master.instrument_for_tradingsymbol(
        "NIFTY-May2026-23650-PE", as_of=date(2026, 5, 19)
    )
    assert row is not None
    assert row["security_id"] == "51365"
    assert row["expiry"] == date(2026, 5, 19)


def test_dhan_exchange_segment_supports_mcx():
    assert dhan_exchange_segment("MCX") == "MCX_FNO"
    assert dhan_exchange_segment("MCX_FNO") == "MCX_FNO"


def test_dhan_resolve_future_tradingsymbol_uses_active_profile():
    service = DhanExecutionService(
        {
            "INSTRUMENT_PROFILE": {
                "symbol": "GOLD MINI",
                "underlying_symbol": "GOLDM",
                "broker_order_exchange": "MCX",
            },
            "DHAN_CLIENT_ID": "x",
            "DHAN_ACCESS_TOKEN": "y",
        }
    )
    service._instruments._rows = [
        {
            "name": "GOLDM",
            "instrument_type": "FUT",
            "expiry": date(2026, 8, 5),
            "tradingsymbol": "GOLDM AUG FUT",
            "security_id": "1",
            "lot_size": 1,
            "exchange_segment": "MCX_FNO",
        },
        {
            "name": "GOLDM",
            "instrument_type": "FUT",
            "expiry": date(2026, 7, 3),
            "tradingsymbol": "GOLDM JUL FUT",
            "security_id": "2",
            "lot_size": 1,
            "exchange_segment": "MCX_FNO",
        },
    ]
    service._instruments._loaded_at = time.time()

    assert service.resolve_future_tradingsymbol("GOLD MINI", date(2026, 6, 25)) == "GOLDM JUL FUT"
