from datetime import date

from app.services.order_execution.broker_factory import (
    build_execution_service,
    broker_execution_provider,
    execution_order_product,
)
from app.services.order_execution.greeks_gate import GreeksThresholds
from app.services.order_execution.dhan_execution import DhanExecutionService
from app.services.order_execution.kite_execution import KiteExecutionService
from app.services.order_execution.upstox_execution import UpstoxExecutionService


def test_build_kite_by_default():
    cfg = {"BROKER_EXECUTION_PROVIDER": "kite"}
    assert isinstance(build_execution_service(cfg), KiteExecutionService)


def test_build_dhan():
    cfg = {
        "BROKER_EXECUTION_PROVIDER": "dhan",
        "DHAN_CLIENT_ID": "1",
        "DHAN_ACCESS_TOKEN": "tok",
    }
    assert isinstance(build_execution_service(cfg), DhanExecutionService)
    assert broker_execution_provider(cfg) == "dhan"
    assert execution_order_product(cfg) == "INTRADAY"


def test_build_upstox():
    cfg = {
        "BROKER_EXECUTION_PROVIDER": "upstox",
        "UPSTOX_API_KEY": "k",
        "UPSTOX_ACCESS_TOKEN": "tok",
    }
    assert isinstance(build_execution_service(cfg), UpstoxExecutionService)
    assert broker_execution_provider(cfg) == "upstox"
    assert execution_order_product(cfg) == "D"


def test_kite_auto_option_selection_can_skip_missing_greeks(monkeypatch):
    svc = KiteExecutionService(
        {
            "KITE_API_KEY": "key",
            "KITE_ACCESS_TOKEN": "token",
            "INSTRUMENT_PROFILE": {
                "symbol": "NIFTY",
                "underlying_symbol": "NIFTY",
                "broker_order_exchange": "NFO",
            },
        }
    )

    rows = [
        {
            "name": "NIFTY",
            "instrument_type": "CE",
            "expiry": date(2026, 7, 30),
            "strike": 25000,
            "tradingsymbol": "NIFTY26JUL25000CE",
        },
        {
            "name": "NIFTY",
            "instrument_type": "PE",
            "expiry": date(2026, 7, 30),
            "strike": 25000,
            "tradingsymbol": "NIFTY26JUL25000PE",
        },
    ]
    monkeypatch.setattr(svc, "nfo_instrument_rows", lambda force_refresh=False: rows)
    monkeypatch.setattr(svc, "quote_greeks", lambda full_symbol: None)

    gdict, sym, detail = svc.select_nifty_option_version1(
        spot=25010.0,
        side="LONG",
        tier="TIER_1",
        thresholds=GreeksThresholds(),
        calendar_date=date(2026, 7, 1),
        strike_step=50,
        skip_if_missing=True,
    )

    assert gdict is None
    assert sym == "NIFTY26JUL25000CE"
    assert detail == "NIFTY26JUL25000CE: greeks_skipped_missing_quote"
