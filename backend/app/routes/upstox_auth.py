from flask import Blueprint, current_app, jsonify, request

from ..services.upstox_token_store import (
    apply_runtime_upstox_token,
    read_runtime_upstox_token,
    write_runtime_upstox_token,
)

upstox_auth_bp = Blueprint("upstox_auth", __name__)


def _status_payload() -> dict:
    cfg = current_app.config
    stored = read_runtime_upstox_token()
    runtime_token = str(stored.get("upstox_access_token") or "").strip()
    config_token = str(cfg.get("UPSTOX_ACCESS_TOKEN") or "").strip()
    token_source = str(stored.get("token_source") or "").strip() if runtime_token else ("config" if config_token else "missing")
    updated_at_utc = stored.get("updated_at_utc") if runtime_token else None
    return {
        "token_present": bool(runtime_token or config_token),
        "token_source": token_source,
        "updated_at_utc": updated_at_utc,
        "api_key_present": bool(str(cfg.get("UPSTOX_API_KEY") or "").strip()),
        "api_base_url": str(cfg.get("UPSTOX_BASE_URL") or ""),
        "hft_base_url": str(cfg.get("UPSTOX_HFT_BASE_URL") or ""),
    }


@upstox_auth_bp.get("/auth/upstox/status")
def upstox_status():
    return jsonify(_status_payload())


@upstox_auth_bp.put("/auth/upstox/token")
def update_upstox_token():
    payload = request.get_json(silent=True) or {}
    access_token = str(payload.get("access_token") or "").strip()
    if not access_token:
        return jsonify({"error": "access_token is required"}), 400

    stored = write_runtime_upstox_token(access_token)
    current_app.config["UPSTOX_ACCESS_TOKEN"] = access_token
    apply_runtime_upstox_token(current_app.config)
    response = _status_payload()
    response["updated_at_utc"] = stored.get("updated_at_utc")
    return jsonify(response)
