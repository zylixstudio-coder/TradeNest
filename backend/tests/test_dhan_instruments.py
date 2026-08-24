from app.services.order_execution.dhan_instruments import (
    load_nifty_nfo_rows_from_csv_text,
    normalize_dhan_csv_row,
)


SAMPLE_ROW = (
    "NSE,D,35022,NA,OPTIDX,26000,NIFTY,NIFTY-Jul2026-29300-CE,"
    "NIFTY 28 JUL 29300 CALL,OP,NA,65.0,2026-07-28,29300.00000,CE,5.0000,M\n"
)
SAMPLE_FUT_ROW = (
    "NSE,D,61093,NA,FUTIDX,26000,NIFTY,NIFTY-Jul2026-FUT,"
    "NIFTY JUL FUT,OP,NA,65.0,2026-07-30,,XX,5.0000,M\n"
)

HEADER = (
    "EXCH_ID,SEGMENT,SECURITY_ID,ISIN,INSTRUMENT,UNDERLYING_SECURITY_ID,"
    "UNDERLYING_SYMBOL,SYMBOL_NAME,DISPLAY_NAME,INSTRUMENT_TYPE,SERIES,LOT_SIZE,"
    "SM_EXPIRY_DATE,STRIKE_PRICE,OPTION_TYPE,TICK_SIZE,EXPIRY_FLAG\n"
)


def test_normalize_dhan_nifty_option():
    row = dict(
        zip(
            HEADER.strip().split(","),
            SAMPLE_ROW.strip().split(","),
        )
    )
    norm = normalize_dhan_csv_row(row)
    assert norm is not None
    assert norm["tradingsymbol"] == "NIFTY-Jul2026-29300-CE"
    assert norm["security_id"] == "35022"
    assert norm["instrument_type"] == "CE"
    assert norm["strike"] == 29300.0


def test_load_nifty_nfo_rows_filters_non_nifty():
    text = HEADER + SAMPLE_ROW + "NSE,E,1,NA,EQUITY,0,RELIANCE,RELIANCE,RELIANCE,EQ,NA,1.0,,0,XX,0.05,M\n"
    rows = load_nifty_nfo_rows_from_csv_text(text)
    assert len(rows) == 1
    assert rows[0]["name"] == "NIFTY"


def test_normalize_dhan_nifty_future():
    row = dict(
        zip(
            HEADER.strip().split(","),
            SAMPLE_FUT_ROW.strip().split(","),
        )
    )
    norm = normalize_dhan_csv_row(row)
    assert norm is not None
    assert norm["tradingsymbol"] == "NIFTY-Jul2026-FUT"
    assert norm["security_id"] == "61093"
    assert norm["instrument_type"] == "FUT"
    assert norm["strike"] is None


def test_normalize_dhan_sensex_rows():
    sensex_option = (
        "BSE,D,1100130,NA,OPTIDX,1,SENSEX,BSXOPT,"
        "SENSEX 30 DEC 68000 PUT,OPTIDX,NA,20.0,2027-12-30,68000.00000,PE,5.0000,H\n"
    )
    sensex_future = (
        "BSE,D,1105863,NA,FUTIDX,1,SENSEX,BSXFUT,"
        "SENSEX JUN FUT,FUTIDX,NA,20.0,2026-06-25,0.00000,,5.0000,M\n"
    )
    option_row = dict(zip(HEADER.strip().split(","), sensex_option.strip().split(",")))
    future_row = dict(zip(HEADER.strip().split(","), sensex_future.strip().split(",")))

    opt_norm = normalize_dhan_csv_row(option_row)
    fut_norm = normalize_dhan_csv_row(future_row)

    assert opt_norm is not None
    assert fut_norm is not None
    assert opt_norm["name"] == "SENSEX"
    assert opt_norm["exchange_segment"] == "BSE_FNO"
    assert opt_norm["strike"] == 68000.0
    assert fut_norm["instrument_type"] == "FUT"
    assert fut_norm["name"] == "SENSEX"


def test_normalize_dhan_gold_mini_mcx_rows():
    gold_mini_future = (
        "MCX,M,491727,NA,FUTCOM,117,GOLDM,GOLDM,GOLDM JUN FUT,GOLDM JUN FUT,FUTCOM,2,2026-06-05,0.00000,XX,100.0000,M\n"
    )
    gold_mini_option = (
        "MCX,M,563947,NA,OPTFUT,117,GOLDM,GOLDM,GOLDM 29 MAY 164500 CALL,GOLDM 29 MAY 164500 CALL,OPTFUT,2,2026-05-29,164500.00000,CE,50.0000,M\n"
    )
    future_row = dict(zip(HEADER.strip().split(","), gold_mini_future.strip().split(",")))
    option_row = dict(zip(HEADER.strip().split(","), gold_mini_option.strip().split(",")))

    fut_norm = normalize_dhan_csv_row(future_row)
    opt_norm = normalize_dhan_csv_row(option_row)

    assert fut_norm is not None
    assert opt_norm is not None
    assert fut_norm["name"] == "GOLDM"
    assert fut_norm["exchange_segment"] == "MCX_FNO"
    assert fut_norm["instrument_type"] == "FUT"
    assert opt_norm["name"] == "GOLDM"
    assert opt_norm["exchange_segment"] == "MCX_FNO"
    assert opt_norm["instrument_type"] == "CE"
