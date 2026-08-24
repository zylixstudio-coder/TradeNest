from flask import Blueprint, current_app, jsonify, request

from ..instrument_policy import SUPPORTED_INSTRUMENTS_LABEL, is_allowed_underlying
from ..models import RegimeSnapshot

regime_bp = Blueprint("regime", __name__)


@regime_bp.get("/regime/latest")
def latest_regime():
    symbol = (request.args.get("symbol") or "").strip()
    if symbol and not is_allowed_underlying(symbol):
        return jsonify(
            {
                "error": f"Only {SUPPORTED_INSTRUMENTS_LABEL} is supported.",
                "symbol": symbol,
            }
        ), 400
    query = RegimeSnapshot.query
    if symbol:
        query = query.filter_by(symbol=symbol.strip().upper())
    else:
        default_symbol = str(current_app.config.get("TRADING_INSTRUMENT") or "NIFTY").strip().upper()
        query = query.filter_by(symbol=default_symbol)
    row = query.order_by(RegimeSnapshot.snapshot_time.desc()).first()
    if not row:
        return jsonify({"message": "No regime snapshots yet."}), 404
    return jsonify(
        {
            "symbol": row.symbol,
            "snapshot_time": row.snapshot_time.isoformat(),
            "tier": row.tier,
            "macro_direction": row.macro_direction,
            "confirmation_passed": row.confirmation_passed,
            "details": row.details,
        }
    )
