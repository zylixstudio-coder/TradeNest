from app.services.order_execution.upstox_execution import (
    UpstoxExecutionService,
    kite_product_to_upstox,
    positions_to_kite_snapshot,
)
from app.services.order_execution.upstox_http import UpstoxApiError


def test_kite_product_to_upstox():
    assert kite_product_to_upstox("MIS") == "D"
    assert kite_product_to_upstox("CNC") == "I"
    assert kite_product_to_upstox("D") == "D"


def test_positions_to_kite_snapshot():
    snap = positions_to_kite_snapshot(
        [
            {
                "trading_symbol": "NIFTY 24500 CE 29 MAY 26",
                "quantity": 65,
                "average_price": 120.5,
                "pnl": 15.25,
                "instrument_token": "NSE_FO|43919",
            }
        ]
    )
    assert snap["day"][0]["tradingsymbol"] == "NIFTY 24500 CE 29 MAY 26"
    assert snap["day"][0]["quantity"] == 65
    assert snap["day"][0]["pnl"] == 15.25


def test_pending_order_does_not_request_trades_for_fill_price():
    class FakeClient:
        trades_requested = False

        def get_order_details(self, _order_id):
            return {"status": "open pending", "filled_quantity": 0, "average_price": 0.0}

        def get_order_trades(self, _order_id):
            self.trades_requested = True
            raise AssertionError("trades must not be queried for an unfilled pending order")

    svc = UpstoxExecutionService(
        {
            "UPSTOX_API_KEY": "key",
            "UPSTOX_ACCESS_TOKEN": "token",
            "UPSTOX_ORDER_DRY_RUN": False,
        }
    )
    fake = FakeClient()
    svc._http = fake

    assert svc.weighted_average_fill_price("oid") is None
    assert fake.trades_requested is False


def test_sandbox_missing_positions_marks_snapshot_unavailable():
    class FakeClient:
        def get_positions(self):
            raise UpstoxApiError("missing", status_code=404)

    svc = UpstoxExecutionService(
        {
            "UPSTOX_API_KEY": "key",
            "UPSTOX_ACCESS_TOKEN": "token",
            "UPSTOX_BASE_URL": "https://api-sandbox.upstox.com/v2",
        }
    )
    svc._http = FakeClient()

    snapshot, ok = svc.fetch_positions_safe()

    assert ok is True
    assert snapshot["positions_unavailable"] is True
