from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlencode

from flask import Blueprint, current_app, jsonify, redirect, request

from ..services.kite_token_store import (
    read_runtime_kite_token,
    write_runtime_kite_token,
)

kite_auth_bp = Blueprint("kite_auth", __name__)


def _refresh_runtime_clients() -> None:
    orchestrator = current_app.extensions.get("trading_orchestrator")
    if orchestrator is None:
        return
    # Pipelines hold KiteDataProvider instances with the previous access token.
    # Resetting cache forces fresh providers on the next cycle without touching trade logic.
    try:
        orchestrator._pipelines.clear()
    except Exception:
        pass


def _apply_token_to_runtime(access_token: str) -> dict:
    stored = write_runtime_kite_token(access_token)
    current_app.config["KITE_ACCESS_TOKEN"] = access_token
    _refresh_runtime_clients()
    return stored


def _frontend_settings_url(*, kite_status: str, detail: str = "") -> str:
    base = str(current_app.config.get("APP_FRONTEND_URL") or "/settings").strip()
    if not base:
        base = "/settings"
    params: dict[str, str] = {"kite": kite_status}
    if detail:
        params["kite_detail"] = detail
    joiner = "&" if "?" in base else "?"
    return f"{base}{joiner}{urlencode(params)}"


def _validate_active_token(api_key: str, api_secret: str, access_token: str) -> tuple[bool, str | None]:
    if not api_key or not api_secret:
        return False, "missing_kite_credentials"
    if not access_token:
        return False, "missing_access_token"
    try:
        from kiteconnect import KiteConnect
    except ImportError:
        return False, "kiteconnect_not_installed"

    try:
        kite = KiteConnect(api_key=api_key)
        kite.set_access_token(access_token)
        kite.profile()
        return True, None
    except Exception as exc:
        message = str(exc).strip() or exc.__class__.__name__
        return False, message[:180]


@kite_auth_bp.get("/auth/kite/status")
def kite_status():
    cfg = dict(current_app.config)
    stored = read_runtime_kite_token()
    stored_token = str(stored.get("kite_access_token") or "").strip()
    config_token = str(cfg.get("KITE_ACCESS_TOKEN") or "").strip()
    api_key = str(cfg.get("KITE_API_KEY") or "").strip()
    api_secret = str(cfg.get("KITE_API_SECRET") or "").strip()
    active_token = stored_token or config_token
    if stored_token:
        source = str(stored.get("token_source") or "database")
    elif config_token:
        source = "config"
    else:
        source = "missing"

    token_valid = False
    token_validation_error: str | None = None
    token_validated_at_utc: str | None = None
    if active_token:
        token_valid, token_validation_error = _validate_active_token(
            api_key,
            api_secret,
            active_token,
        )
        token_validated_at_utc = datetime.now(timezone.utc).isoformat()

    return jsonify(
        {
            "token_present": bool(active_token),
            "token_source": source,
            "updated_at_utc": stored.get("updated_at_utc"),
            "token_valid": token_valid,
            "token_validation_error": token_validation_error,
            "token_validated_at_utc": token_validated_at_utc,
            "redirect_url": str(cfg.get("KITE_REDIRECT_URL") or ""),
            "oauth_callback_url": str(cfg.get("KITE_OAUTH_CALLBACK_URL") or ""),
            "api_key_present": bool(str(cfg.get("KITE_API_KEY") or "").strip()),
            "api_secret_present": bool(str(cfg.get("KITE_API_SECRET") or "").strip()),
        }
    )


@kite_auth_bp.get("/auth/kite/start")
def kite_start():
    api_key = str(current_app.config.get("KITE_API_KEY") or "").strip()
    api_secret = str(current_app.config.get("KITE_API_SECRET") or "").strip()
    if not api_key or not api_secret:
        return (
            jsonify(
                {
                    "error": "KITE_API_KEY and KITE_API_SECRET must be set in backend .env before OAuth login.",
                }
            ),
            400,
        )
    try:
        from kiteconnect import KiteConnect
    except ImportError:
        return jsonify({"error": "kiteconnect package is not installed on the backend."}), 500

    kite = KiteConnect(api_key=api_key)
    return jsonify(
        {
            "login_url": kite.login_url(),
            "oauth_callback_url": str(current_app.config.get("KITE_OAUTH_CALLBACK_URL") or ""),
        }
    )


@kite_auth_bp.get("/auth/kite/callback")
def kite_callback():
    status = str(request.args.get("status") or "").strip().lower()
    if status == "error":
        message = str(request.args.get("message") or "kite_login_failed")
        return redirect(_frontend_settings_url(kite_status="error", detail=message))

    request_token = str(request.args.get("request_token") or "").strip()
    if not request_token:
        return redirect(_frontend_settings_url(kite_status="error", detail="missing_request_token"))

    api_key = str(current_app.config.get("KITE_API_KEY") or "").strip()
    api_secret = str(current_app.config.get("KITE_API_SECRET") or "").strip()
    if not api_key or not api_secret:
        return redirect(_frontend_settings_url(kite_status="error", detail="missing_kite_credentials"))

    try:
        from kiteconnect import KiteConnect
    except ImportError:
        return redirect(_frontend_settings_url(kite_status="error", detail="kiteconnect_not_installed"))

    try:
        kite = KiteConnect(api_key=api_key)
        session = kite.generate_session(request_token, api_secret=api_secret)
        access_token = str((session or {}).get("access_token") or "").strip()
        if not access_token:
            return redirect(_frontend_settings_url(kite_status="error", detail="empty_access_token"))
        _apply_token_to_runtime(access_token)
    except Exception as exc:
        return redirect(_frontend_settings_url(kite_status="error", detail=str(exc)[:180]))

    return redirect(_frontend_settings_url(kite_status="connected"))


@kite_auth_bp.put("/auth/kite/token")
def update_kite_token():
    payload = request.get_json(silent=True) or {}
    access_token = str(payload.get("access_token") or "").strip()
    if not access_token:
        return jsonify({"error": "access_token is required"}), 400
    try:
        stored = _apply_token_to_runtime(access_token)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(
        {
            "ok": True,
            "token_present": True,
            "token_source": stored.get("token_source") or "database",
            "updated_at_utc": stored.get("updated_at_utc"),
        }
    )
