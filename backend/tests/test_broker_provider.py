import sys


def _fresh_app(tmp_path, monkeypatch):
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'broker_provider.db').as_posix()}")
    monkeypatch.setenv("ENABLE_LOOP", "false")
    monkeypatch.setenv("BROKER_EXECUTION_PROVIDER", "kite")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)

    for name in list(sys.modules):
        if name == "app" or name.startswith("app."):
            sys.modules.pop(name, None)

    monkeypatch.setattr(
        "app.services.broker_provider_store._store_path",
        lambda: runtime_dir / "broker_execution_provider.json",
    )

    from app import create_app
    from app.extensions import db

    app = create_app(debug=False)
    with app.app_context():
        db.create_all()
    return app


def test_broker_provider_status_reports_default(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    res = client.get("/api/system/broker/provider")
    assert res.status_code == 200
    body = res.get_json()
    assert body["provider"] == "kite"
    assert body["available_providers"] == ["kite", "dhan", "upstox"]


def test_broker_provider_can_switch_to_upstox(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    res = client.put("/api/system/broker/provider", json={"provider": "upstox"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["ok"] is True
    assert body["provider"] == "upstox"

    status = client.get("/api/health").get_json()
    assert status["broker"]["provider"] == "upstox"
