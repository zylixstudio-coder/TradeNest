from app.services.dhan_postback import event_type_for_dhan_status, normalize_dhan_postback, record_dhan_postback


def test_normalize_dhan_postback():
    body = {
        "orderId": "123",
        "orderStatus": "TRADED",
        "tradingSymbol": "NIFTY24MAY24000CE",
        "transactionType": "BUY",
        "filled_qty": 50,
    }
    out = normalize_dhan_postback(body)
    assert out["order_id"] == "123"
    assert out["order_status"] == "TRADED"
    assert out["trading_symbol"] == "NIFTY24MAY24000CE"
    assert out["filled_qty"] == 50


def test_event_type_for_status():
    assert event_type_for_dhan_status("TRADED") == "DHAN_ORDER_TRADED"
    assert event_type_for_dhan_status("REJECTED") == "DHAN_ORDER_REJECTED"
    assert event_type_for_dhan_status("PENDING") == "DHAN_ORDER_POSTBACK"


def test_record_dhan_postback_persists():
    from app import create_app

    app = create_app(debug=False)
    with app.app_context():
        result = record_dhan_postback({"orderId": "x1", "orderStatus": "PENDING"})
    assert result["ok"] is True
    assert result["event_type"] == "DHAN_ORDER_POSTBACK"
    assert result["event_id"] is not None
