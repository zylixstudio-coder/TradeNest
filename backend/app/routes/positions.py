"""Positions API — Milestone 3 monitoring dashboard."""

from flask import Blueprint, jsonify

from ..models import Position

positions_bp = Blueprint("positions", __name__)


def _serialize_position(row: Position) -> dict:
    return {
        "id": row.id,
        "symbol": row.symbol,
        "side": row.side,
        "status": row.status,
        "tier_at_entry": row.tier_at_entry,
        "entry_time_utc": row.entry_time_utc.isoformat(),
        "entry_underlying_price": row.entry_underlying_price,
        "quantity_lots": row.quantity_lots,
        "initial_stop_price": row.initial_stop_price,
        "current_stop_price": row.current_stop_price,
        "target_price": row.target_price,
        "risk_per_unit": row.risk_per_unit,
        "option_tradingsymbol": row.option_tradingsymbol,
        "avg_entry_price_inr": row.avg_entry_price_inr,
        "avg_exit_price_inr": row.avg_exit_price_inr,
        "exit_reason": row.exit_reason,
        "closed_at_utc": row.closed_at_utc.isoformat() if row.closed_at_utc else None,
        "realized_pnl_inr": row.realized_pnl_inr,
        "net_day_pnl_inr": getattr(row, "net_day_pnl_inr", None),
        "trailing_armed": row.trailing_armed,
        "r_multiple": getattr(row, "r_multiple", None),
        "entry_tk_bias": getattr(row, "entry_tk_bias", None),
    }


@positions_bp.get("/positions/open")
def positions_open():
    rows = Position.query.filter_by(status="OPEN").order_by(Position.entry_time_utc.desc()).all()
    return jsonify([_serialize_position(p) for p in rows])


@positions_bp.get("/positions/recent")
def positions_recent():
    rows = (
        Position.query.filter_by(status="CLOSED")
        .order_by(Position.closed_at_utc.desc())
        .limit(25)
        .all()
    )
    return jsonify([_serialize_position(p) for p in rows])
