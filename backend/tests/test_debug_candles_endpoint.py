def test_debug_recent_candles_returns_404_when_disabled(monkeypatch):
    monkeypatch.setenv("DEBUG_CANDLE_ENDPOINT", "false")
    monkeypatch.setenv("ENABLE_LOOP", "false")

    from app import create_app

    app = create_app(debug=False)
    with app.test_client() as client:
        response = client.get("/api/system/debug/recent-candles?symbol=NIFTY")
    assert response.status_code == 404
