from datetime import datetime, timezone
import sys


def test_trading_activity_all_history_is_chronological(tmp_path, monkeypatch):
    db_path = tmp_path / "trading_logs.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("ENABLE_LOOP", "false")

    for name in [module_name for module_name in list(sys.modules) if module_name == "app" or module_name.startswith("app.")]:
        sys.modules.pop(name, None)

    from app import create_app
    from app.extensions import db
    from app.models import SystemEvent

    app = create_app(debug=False)
    with app.app_context():
        db.create_all()
        db.session.add_all(
            [
                SystemEvent(
                    id=1,
                    event_type="TRADE_POSITION_OPENED",
                    event_time=datetime(2026, 6, 1, 9, 15, tzinfo=timezone.utc),
                    payload={"symbol": "NIFTY", "tier_at_entry": "TIER_1"},
                ),
                SystemEvent(
                    id=2,
                    event_type="TRADE_POSITION_CLOSED",
                    event_time=datetime(2026, 6, 2, 15, 10, tzinfo=timezone.utc),
                    payload={"symbol": "NIFTY", "tier_at_entry": "TIER_1", "reason": "target_2R"},
                ),
                SystemEvent(
                    id=3,
                    event_type="TRADE_SKIP_OPEN",
                    event_time=datetime(2026, 6, 3, 9, 20, tzinfo=timezone.utc),
                    payload={"symbol": "NIFTY", "reason": "market_closed"},
                ),
                SystemEvent(
                    id=4,
                    event_type="TRADE_CLOSE_FAILED",
                    event_time=datetime(2026, 6, 4, 15, 5, tzinfo=timezone.utc),
                    payload={"symbol": "NIFTY", "reason": "expired_or_missing_instrument", "error": {"error": "kite reject"}},
                ),
            ]
        )
        db.session.commit()

    with app.test_client() as client:
        response = client.get("/api/trading/activity?all=true&order=asc")

    assert response.status_code == 200
    rows = response.get_json()
    assert [row["event_type"] for row in rows] == [
        "TRADE_POSITION_OPENED",
        "TRADE_POSITION_CLOSED",
        "TRADE_SKIP_OPEN",
        "TRADE_CLOSE_FAILED",
    ]
    assert [row["id"] for row in rows] == sorted(row["id"] for row in rows)
