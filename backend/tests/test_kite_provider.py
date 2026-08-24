from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.providers import factory as kite_factory
from app.services.providers.kite_provider import KiteDataProvider


def test_closed_rows_excludes_forming_hourly_candle():
    provider = KiteDataProvider.__new__(KiteDataProvider)
    provider.exchange_tz = ZoneInfo("Asia/Kolkata")
    rows = [
        {"date": datetime(2026, 5, 25, 12, 0, tzinfo=provider.exchange_tz), "close": 100.0},
        {"date": datetime(2026, 5, 25, 13, 0, tzinfo=provider.exchange_tz), "close": 99.0},
    ]

    closed = provider._closed_rows(
        rows,
        60,
        datetime(2026, 5, 25, 13, 45, tzinfo=provider.exchange_tz),
    )

    assert [row["close"] for row in closed] == [100.0]


def test_closed_rows_includes_bar_at_close_boundary():
    provider = KiteDataProvider.__new__(KiteDataProvider)
    provider.exchange_tz = ZoneInfo("Asia/Kolkata")
    rows = [{"date": datetime(2026, 5, 25, 13, 0, tzinfo=provider.exchange_tz), "close": 99.0}]

    closed = provider._closed_rows(
        rows,
        60,
        datetime(2026, 5, 25, 14, 0, tzinfo=provider.exchange_tz),
    )

    assert [row["close"] for row in closed] == [99.0]


def test_aggregate_to_2h_uses_mcx_session_alignment():
    provider = KiteDataProvider.__new__(KiteDataProvider)
    provider.exchange_tz = ZoneInfo("Asia/Kolkata")
    rows = [
        {"date": datetime(2026, 6, 15, 9, 0, tzinfo=provider.exchange_tz), "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 1.0},
        {"date": datetime(2026, 6, 15, 10, 0, tzinfo=provider.exchange_tz), "open": 100.5, "high": 102.0, "low": 100.0, "close": 101.0, "volume": 1.0},
        {"date": datetime(2026, 6, 15, 11, 0, tzinfo=provider.exchange_tz), "open": 101.0, "high": 103.0, "low": 100.5, "close": 102.0, "volume": 1.0},
        {"date": datetime(2026, 6, 15, 12, 0, tzinfo=provider.exchange_tz), "open": 102.0, "high": 104.0, "low": 101.0, "close": 103.0, "volume": 1.0},
        {"date": datetime(2026, 6, 15, 13, 0, tzinfo=provider.exchange_tz), "open": 103.0, "high": 105.0, "low": 102.0, "close": 104.0, "volume": 1.0},
        {"date": datetime(2026, 6, 15, 14, 0, tzinfo=provider.exchange_tz), "open": 104.0, "high": 106.0, "low": 103.0, "close": 105.0, "volume": 1.0},
    ]

    bars = provider._aggregate_to_2h(
        "GOLD",
        rows,
        count=10,
        now=datetime(2026, 6, 15, 10, 0, tzinfo=ZoneInfo("UTC")),
        market="MCX",
    )

    assert len(bars) == 3
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(bar.open_time.astimezone(ist).hour, bar.open_time.astimezone(ist).minute) for bar in bars]
    closes = [(bar.close_time.astimezone(ist).hour, bar.close_time.astimezone(ist).minute) for bar in bars]
    assert opens == [(9, 0), (11, 0), (13, 0)]
    assert closes == [(11, 0), (13, 0), (15, 0)]


def test_aggregate_to_10m_uses_mcx_session_alignment():
    provider = KiteDataProvider.__new__(KiteDataProvider)
    provider.exchange_tz = ZoneInfo("Asia/Kolkata")
    rows = [
        {"date": datetime(2026, 7, 2, 17, 0, tzinfo=provider.exchange_tz), "open": 140.0, "high": 141.0, "low": 139.5, "close": 140.5, "volume": 1.0},
        {"date": datetime(2026, 7, 2, 17, 5, tzinfo=provider.exchange_tz), "open": 140.5, "high": 142.0, "low": 140.0, "close": 141.5, "volume": 1.0},
        {"date": datetime(2026, 7, 2, 17, 10, tzinfo=provider.exchange_tz), "open": 141.5, "high": 143.0, "low": 141.0, "close": 142.0, "volume": 1.0},
        {"date": datetime(2026, 7, 2, 17, 15, tzinfo=provider.exchange_tz), "open": 142.0, "high": 143.5, "low": 141.5, "close": 143.0, "volume": 1.0},
    ]

    bars = provider._aggregate_to_10m(
        "GOLD MINI",
        rows,
        count=10,
        now=datetime(2026, 7, 2, 12, 20, tzinfo=ZoneInfo("UTC")),
        market="MCX",
    )

    assert len(bars) == 2
    ist = ZoneInfo("Asia/Kolkata")
    opens = [(bar.open_time.astimezone(ist).hour, bar.open_time.astimezone(ist).minute) for bar in bars]
    assert opens == [(17, 0), (17, 10)]
    assert bars[-1].close == 143.0


def test_resolve_kite_token_from_local_master_for_gold_mini(tmp_path, monkeypatch):
    csv_path = Path(tmp_path / "instruments.csv")
    csv_path.write_text(
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "510764,1102079,GOLDM26JULFUT,GOLDM,0,2026-07-03,0,1,1,FUT,MCX-FUT,MCX\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kite_factory, "_LOCAL_KITE_INSTRUMENTS_PATH", csv_path)

    token = kite_factory._resolve_kite_token_from_local_master(
        "GOLD MINI",
        profile={"symbol": "GOLD MINI", "underlying_symbol": "GOLDM", "market": "MCX"},
        as_of=date(2026, 6, 25),
    )

    assert token == 510764


def test_augment_missing_kite_tokens_adds_gold_mini(tmp_path, monkeypatch):
    csv_path = Path(tmp_path / "instruments.csv")
    csv_path.write_text(
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "510764,1102079,GOLDM26JULFUT,GOLDM,0,2026-07-03,0,1,1,FUT,MCX-FUT,MCX\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kite_factory, "_LOCAL_KITE_INSTRUMENTS_PATH", csv_path)

    tokens = kite_factory._augment_missing_kite_tokens(
        {
            "SYMBOLS": ["GOLD MINI"],
            "INSTRUMENT_PROFILE": {"symbol": "GOLD MINI", "underlying_symbol": "GOLDM", "market": "MCX"},
            "_TOKEN_LOOKUP_DATE": date(2026, 6, 25),
        },
        {},
    )

    assert tokens == {"GOLD MINI": 510764}


def test_augment_kite_tokens_overrides_wrong_exchange_token_for_futures(tmp_path, monkeypatch):
    csv_path = Path(tmp_path / "instruments.csv")
    csv_path.write_text(
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "142316039,555922,GOLDM26AUGFUT,GOLDM,0,2026-08-05,0,1,1,FUT,MCX-FUT,MCX\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kite_factory, "_LOCAL_KITE_INSTRUMENTS_PATH", csv_path)

    tokens = kite_factory._augment_missing_kite_tokens(
        {
            "SYMBOLS": ["GOLD MINI"],
            "INSTRUMENT_PROFILE": {"symbol": "GOLD MINI", "underlying_symbol": "GOLDM", "market": "MCX"},
            "_TOKEN_LOOKUP_DATE": date(2026, 7, 6),
        },
        {"GOLD MINI": 555922},
    )

    assert tokens == {"GOLD MINI": 142316039}


def test_resolve_kite_token_picks_nearest_unexpired_contract(tmp_path, monkeypatch):
    csv_path = Path(tmp_path / "instruments.csv")
    csv_path.write_text(
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "130755591,510764,GOLDM26JULFUT,GOLDM,0,2026-07-03,0,1,1,FUT,MCX-FUT,MCX\n"
        "142316039,555922,GOLDM26AUGFUT,GOLDM,0,2026-08-05,0,1,1,FUT,MCX-FUT,MCX\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kite_factory, "_LOCAL_KITE_INSTRUMENTS_PATH", csv_path)

    token = kite_factory._resolve_kite_token_from_local_master(
        "GOLD MINI",
        profile={"symbol": "GOLD MINI", "underlying_symbol": "GOLDM", "market": "MCX"},
        as_of=date(2026, 7, 6),
    )

    assert token == 142316039
