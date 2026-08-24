import sys
from unittest.mock import MagicMock, patch


def _fresh_app(tmp_path, monkeypatch):
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'kite_auth.db').as_posix()}")
    monkeypatch.setenv("ENABLE_LOOP", "false")
    monkeypatch.setenv("KITE_API_KEY", "test_api_key")
    monkeypatch.setenv("KITE_API_SECRET", "test_api_secret")
    monkeypatch.delenv("KITE_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("APP_FRONTEND_URL", "http://localhost/settings")
    monkeypatch.setenv("KITE_OAUTH_CALLBACK_URL", "http://localhost/api/auth/kite/callback")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)

    for name in list(sys.modules):
        if name == "app" or name.startswith("app."):
            sys.modules.pop(name, None)

    monkeypatch.setattr(
        "app.services.kite_token_store._store_path",
        lambda: runtime_dir / "kite_access_token.json",
    )

    from app import create_app
    from app.extensions import db
    from app.services.kite_token_store import apply_runtime_kite_token

    app = create_app(debug=False)
    with app.app_context():
        db.create_all()
        apply_runtime_kite_token(app.config)
    return app


def test_kite_status_reports_missing_token(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()
    res = client.get("/api/auth/kite/status")
    assert res.status_code == 200
    body = res.get_json()
    assert body["token_present"] is False
    assert body["token_valid"] is False
    assert body["api_key_present"] is True
    assert body["api_secret_present"] is True
    assert "oauth_callback_url" in body


def test_kite_status_verifies_token_when_present(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()
    client.put("/api/auth/kite/token", json={"access_token": "manual_token_xyz"})

    mock_kite = MagicMock()
    mock_kite.profile.return_value = {"user_name": "test"}

    with patch("kiteconnect.KiteConnect", return_value=mock_kite):
        res = client.get("/api/auth/kite/status")

    assert res.status_code == 200
    body = res.get_json()
    assert body["token_present"] is True
    assert body["token_valid"] is True
    assert body["token_validation_error"] is None
    mock_kite.set_access_token.assert_called_once_with("manual_token_xyz")
    mock_kite.profile.assert_called_once()


def test_kite_status_marks_invalid_token_when_profile_fails(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()
    client.put("/api/auth/kite/token", json={"access_token": "manual_token_xyz"})

    mock_kite = MagicMock()
    mock_kite.profile.side_effect = Exception("Incorrect `api_key` or `access_token`.")

    with patch("kiteconnect.KiteConnect", return_value=mock_kite):
        res = client.get("/api/auth/kite/status")

    assert res.status_code == 200
    body = res.get_json()
    assert body["token_present"] is True
    assert body["token_valid"] is False
    assert "Incorrect" in body["token_validation_error"]


def test_kite_start_returns_login_url(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    mock_kite = MagicMock()
    mock_kite.login_url.return_value = "https://kite.zerodha.com/connect/login?api_key=test"

    with patch("kiteconnect.KiteConnect", return_value=mock_kite):
        res = client.get("/api/auth/kite/start")

    assert res.status_code == 200
    body = res.get_json()
    assert body["login_url"].startswith("https://kite.zerodha.com/")


def test_kite_callback_stores_database_token(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    mock_kite = MagicMock()
    mock_kite.generate_session.return_value = {"access_token": "runtime_token_abc"}

    with patch("kiteconnect.KiteConnect", return_value=mock_kite):
        res = client.get("/api/auth/kite/callback?request_token=req123", follow_redirects=False)

    assert res.status_code == 302
    assert "kite=connected" in res.headers["Location"]

    status = client.get("/api/auth/kite/status").get_json()
    assert status["token_present"] is True
    assert status["token_source"] == "database"


def test_kite_put_token_updates_database(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    res = client.put("/api/auth/kite/token", json={"access_token": "manual_token_xyz"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["ok"] is True
    assert body["token_present"] is True
    assert body["token_source"] == "database"

    status = client.get("/api/auth/kite/status").get_json()
    assert status["token_present"] is True
    assert status["token_source"] == "database"

    with app.app_context():
        from app.extensions import db
        from app.models import KiteCredential

        row = db.session.query(KiteCredential).first()
        assert row is not None
        assert row.access_token == "manual_token_xyz"


def test_kite_put_token_replaces_previous_database_row(tmp_path, monkeypatch):
    app = _fresh_app(tmp_path, monkeypatch)
    client = app.test_client()

    first = client.put("/api/auth/kite/token", json={"access_token": "first_token_abcdefghij"})
    second = client.put("/api/auth/kite/token", json={"access_token": "second_token_abcdefghij"})
    assert first.status_code == 200
    assert second.status_code == 200

    status = client.get("/api/auth/kite/status").get_json()
    assert status["token_present"] is True

    with app.app_context():
        from app.extensions import db
        from app.models import KiteCredential

        rows = db.session.query(KiteCredential).all()
        assert len(rows) == 1
        assert rows[0].access_token == "second_token_abcdefghij"
