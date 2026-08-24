from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from ..extensions import db
from ..instrument_policy import SUPPORTED_INSTRUMENTS_LABEL, is_allowed_underlying, normalize_underlying_symbols
from ..instrument_runtime import (
    SUPPORTED_INSTRUMENTS,
    sync_enabled_symbols_to_config,
    get_or_create_timeframe_setting,
    serialize_timeframe_setting,
    update_timeframe_setting,
)

instrument_settings_bp = Blueprint("instrument_settings", __name__)


def _request_symbols() -> list[str]:
    raw = (request.args.get("symbols") or "").strip()
    if raw:
        return normalize_underlying_symbols([part for part in raw.split(",") if part.strip()])
    return list(SUPPORTED_INSTRUMENTS)


@instrument_settings_bp.get("/instrument-timeframe-settings")
def list_timeframe_settings():
    symbols = _request_symbols()
    if not symbols:
        return jsonify({"settings": [], "symbols": []})
    out: list[dict] = []
    for symbol in symbols:
        row, _created = get_or_create_timeframe_setting(db.session, symbol)
        out.append(serialize_timeframe_setting(row, symbol=symbol))
    db.session.commit()
    return jsonify({"symbols": symbols, "settings": out})


@instrument_settings_bp.put("/instrument-timeframe-settings/<symbol>")
def save_timeframe_settings(symbol: str):
    sym = (symbol or "").strip().upper()
    if not sym:
        return jsonify({"error": "symbol is required"}), 400
    if not is_allowed_underlying(sym):
        return jsonify({"error": f"Only {SUPPORTED_INSTRUMENTS_LABEL} is supported.", "symbol": sym}), 400

    payload = request.get_json(silent=True) or {}
    updates = {
        "use_4h_macro": payload.get("use_4h_macro"),
        "use_2h_macro": payload.get("use_2h_macro"),
        "use_1h_macro": payload.get("use_1h_macro"),
        "use_1d_macro": payload.get("use_1d_macro"),
        "use_4h": payload.get("use_4h"),
        "use_2h": payload.get("use_2h"),
        "use_1h": payload.get("use_1h"),
        "use_15m": payload.get("use_15m"),
        "use_10m": payload.get("use_10m"),
        "use_1m": payload.get("use_1m"),
        "trade_enabled": payload.get("trade_enabled", True),
        "use_fixed_stop_loss": payload.get("use_fixed_stop_loss"),
        "fixed_stop_loss_pct": payload.get("fixed_stop_loss_pct"),
        "use_fixed_target_price": payload.get("use_fixed_target_price"),
        "fixed_target_price_pct": payload.get("fixed_target_price_pct"),
        "theta_flat_exit_minutes": payload.get("theta_flat_exit_minutes"),
        "theta_flat_exit_max_r": payload.get("theta_flat_exit_max_r"),
        "universal_under_half_r_wait_minutes": payload.get("universal_under_half_r_wait_minutes"),
        "universal_under_half_r_min_r": payload.get("universal_under_half_r_min_r"),
        "base_atr_timeframe": payload.get("base_atr_timeframe"),
    }
    try:
        row, _created = update_timeframe_setting(db.session, sym, **updates)
        db.session.commit()
        enabled_symbols = sync_enabled_symbols_to_config(db.session, current_app.config)
        db.session.commit()
        current_app.logger.info("Enabled runtime symbols updated: %s", enabled_symbols)
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc), "symbol": sym}), 400
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to update timeframe settings for %s", sym)
        return jsonify({"error": "failed to update instrument settings", "symbol": sym}), 500

    if row is None:
        return jsonify({"error": "failed to update instrument settings", "symbol": sym}), 500
    return jsonify({"setting": serialize_timeframe_setting(row, symbol=sym)})
