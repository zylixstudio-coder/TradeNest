from app.services.order_execution.dhan_execution import (
    kite_product_to_dhan,
    positions_to_kite_snapshot,
)


def test_kite_product_to_dhan():
    assert kite_product_to_dhan("MIS") == "INTRADAY"
    assert kite_product_to_dhan("CNC") == "CNC"


def test_positions_to_kite_snapshot():
    snap = positions_to_kite_snapshot(
        [
            {
                "tradingSymbol": "NIFTY-Jul2026-29300-CE",
                "netQty": 65,
                "buyAvg": 120.5,
                "sellAvg": 0.0,
                "realizedProfit": 10.0,
                "unrealizedProfit": 5.0,
            }
        ]
    )
    assert snap["day"][0]["tradingsymbol"] == "NIFTY-Jul2026-29300-CE"
    assert snap["day"][0]["quantity"] == 65
    assert snap["day"][0]["pnl"] == 15.0
