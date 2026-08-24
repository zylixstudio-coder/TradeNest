"""Trading activity persisted in ``system_events`` - entries, exits, skips, failures."""

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from ..instrument_policy import SUPPORTED_INSTRUMENTS_LABEL, is_allowed_underlying
from ..models import SystemEvent
from ..services.trade_chart import CHART_TIMEFRAMES, build_trade_chart_payload

trading_bp = Blueprint("trading", __name__)

_TRADING_EVENT_TYPES = (
    "TRADE_OPEN_REQUEST",
    "TRADE_POSITION_OPENED",
    "TRADE_POSITION_CLOSED",
    "TRADE_CLOSE_FAILED",
    "TRADE_OPEN_RETRY",
    "TRADE_SKIP_OPEN",
    "TRADE_OPEN_FAILED",
    # Legacy rows written before rename:
    "MILESTONE2_POSITION_OPENED",
    "MILESTONE2_POSITION_CLOSED",
    "MILESTONE2_SKIP_OPEN",
    "MILESTONE2_OPEN_FAILED",
)


def _parse_bool_arg(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@trading_bp.get("/trading/activity")
def trading_activity():
    """
    Filtered trade log for clients: BUY (open), SELL (exit), skips, failed opens.
    Query: ``limit`` (1-500), optional ``symbol`` (exact match on payload.symbol),
    optional ``all=true`` to return the full history, optional ``order=asc|desc``.
    """
    try:
        lim = int(request.args.get("limit", "250"))
    except ValueError:
        lim = 250
    lim = max(1, min(lim, 500))
    symbol_filter = (request.args.get("symbol") or "").strip().upper()
    fetch_all = _parse_bool_arg(request.args.get("all"))
    order = (request.args.get("order") or ("asc" if fetch_all else "desc")).strip().lower()
    if order not in {"asc", "desc"}:
        return jsonify({"error": "order must be asc or desc", "order": order}), 400

    query = SystemEvent.query.filter(SystemEvent.event_type.in_(_TRADING_EVENT_TYPES))
    query = query.order_by(
        SystemEvent.event_time.asc() if order == "asc" else SystemEvent.event_time.desc(),
        SystemEvent.id.asc() if order == "asc" else SystemEvent.id.desc(),
    )
    if not fetch_all:
        query = query.limit(lim if not symbol_filter else min(lim * 4, 800))

    rows = query.all()

    out = []
    for row in rows:
        payload = row.payload if isinstance(row.payload, dict) else {}
        sym = str(payload.get("symbol") or "").upper()
        if symbol_filter and sym != symbol_filter:
            continue
        out.append(
            {
                "id": row.id,
                "event_type": row.event_type,
                "event_time": row.event_time.isoformat(),
                "payload": payload,
            }
        )
        if not fetch_all and len(out) >= lim:
            break

    return jsonify(out)


@trading_bp.get("/trading/chart")
def trading_chart():
    """
    Session OHLC series plus bot buy/sell markers (from ``positions``).
    Query: ``symbol``, ``limit`` (default 180, max varies by timeframe), ``timeframe``
    (1m, 5m, 10m, 15m, 30m, 1h, 2h, 4h, or 1d), optional ``session_date`` (YYYY-MM-DD, IST calendar day).
    """
    symbol = (request.args.get("symbol") or current_app.config.get("TRADING_INSTRUMENT") or "NIFTY").strip().upper()
    if not is_allowed_underlying(symbol):
        return jsonify({"error": f"Only {SUPPORTED_INSTRUMENTS_LABEL} is supported.", "symbol": symbol}), 400
    try:
        lim = int(request.args.get("limit", "180"))
    except ValueError:
        lim = 180
    session_date = None
    raw_date = (request.args.get("session_date") or "").strip()
    if raw_date:
        try:
            from datetime import date as date_cls

            session_date = date_cls.fromisoformat(raw_date)
        except ValueError:
            return jsonify({"error": "session_date must be YYYY-MM-DD", "session_date": raw_date}), 400
    tf = (request.args.get("timeframe") or "5m").strip().lower()
    if tf not in CHART_TIMEFRAMES:
        return jsonify(
            {"error": "timeframe must be 1m, 5m, 10m, 15m, 30m, 1h, 2h, 4h, or 1d", "timeframe": tf}
        ), 400
    before_time_utc = None
    raw_before = (request.args.get("before_time") or "").strip()
    if raw_before:
        try:
            before_time_utc = datetime.fromisoformat(raw_before.replace("Z", "+00:00"))
            if before_time_utc.tzinfo is None:
                before_time_utc = before_time_utc.replace(tzinfo=timezone.utc)
            else:
                before_time_utc = before_time_utc.astimezone(timezone.utc)
        except ValueError:
            return jsonify({"error": "before_time must be ISO datetime", "before_time": raw_before}), 400
    tz = current_app.config.get("APP_TIMEZONE", "Asia/Kolkata")
    payload = build_trade_chart_payload(
        symbol,
        bar_limit=lim,
        app_timezone=str(tz),
        session_date=session_date,
        timeframe=tf,
        before_time_utc=before_time_utc,
    )
    return jsonify(payload)
