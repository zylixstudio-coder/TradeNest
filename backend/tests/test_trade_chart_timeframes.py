from __future__ import annotations

from datetime import date
import sys


class _FakeQuery:
    def filter_by(self, **_kwargs):
        return self

    def filter(self, *_args, **_kwargs):
        return self

    def order_by(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    def all(self):
        return []

    def first(self):
        return None


def test_trade_chart_route_accepts_15m_and_2h(monkeypatch, tmp_path):
    db_path = tmp_path / "trade_chart.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("ENABLE_LOOP", "false")

    for name in [module_name for module_name in list(sys.modules) if module_name == "app" or module_name.startswith("app.")]:
        sys.modules.pop(name, None)

    from app import create_app
    import app.routes.trading_logs as trading_logs

    monkeypatch.setattr(
        trading_logs,
        "build_trade_chart_payload",
        lambda *args, **kwargs: {"timeframe": kwargs["timeframe"], "bars": [], "markers": []},
    )

    app = create_app(debug=False)
    with app.test_client() as client:
        response_15m = client.get("/api/trading/chart?symbol=NIFTY&timeframe=15m")
        response_2h = client.get("/api/trading/chart?symbol=NIFTY&timeframe=2h")

    assert response_15m.status_code == 200
    assert response_15m.get_json()["timeframe"] == "15m"
    assert response_2h.status_code == 200
    assert response_2h.get_json()["timeframe"] == "2h"


def test_trade_chart_service_accepts_15m_and_2h(monkeypatch):
    from app import create_app
    from app.models import Candle, Position
    from app.services.trade_chart import build_trade_chart_payload

    app = create_app(debug=False)
    with app.app_context():
        fake_query = _FakeQuery()
        monkeypatch.setattr(Candle, "query", fake_query, raising=False)
        monkeypatch.setattr(Position, "query", fake_query, raising=False)

        for timeframe in ("15m", "2h"):
            payload = build_trade_chart_payload(
                "NIFTY",
                bar_limit=180,
                app_timezone="Asia/Kolkata",
                session_date=date(2026, 6, 30),
                timeframe=timeframe,
            )
            assert payload["timeframe"] == timeframe
