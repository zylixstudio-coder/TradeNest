from flask import Blueprint, current_app, jsonify

from ..instrument_policy import normalize_underlying_symbols
from ..services.order_execution.broker_factory import broker_execution_provider, build_execution_service

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def health_check():
    cfg = dict(current_app.config)
    provider = broker_execution_provider(cfg)
    broker = build_execution_service(cfg)
    broker_info: dict = {
        "provider": provider,
        "enabled": broker.enabled(),
        "dry_run": broker.dry_run(),
    }
    if provider == "dhan":
        broker_info["api_base_url"] = cfg.get("DHAN_API_BASE_URL")
        broker_info["client_id_set"] = bool(cfg.get("DHAN_CLIENT_ID"))
    if provider == "upstox":
        broker_info["api_base_url"] = cfg.get("UPSTOX_BASE_URL")
        broker_info["hft_base_url"] = cfg.get("UPSTOX_HFT_BASE_URL")
        broker_info["api_key_set"] = bool(cfg.get("UPSTOX_API_KEY"))
    raw_symbols = current_app.config.get("SYMBOLS", ["NIFTY"])
    if isinstance(raw_symbols, str):
        symbols = normalize_underlying_symbols([x for x in raw_symbols.split(",") if x.strip()])
    else:
        symbols = normalize_underlying_symbols(list(raw_symbols or []))

    return jsonify(
        {
            "status": "ok",
            "loop_enabled": current_app.config["ENABLE_LOOP"],
            "symbols": symbols,
            "broker": broker_info,
        }
    )
