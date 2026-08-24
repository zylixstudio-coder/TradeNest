from flask import Blueprint, current_app, jsonify, request

from ..instrument_policy import SUPPORTED_INSTRUMENTS_LABEL, is_allowed_underlying
from ..models import SystemEvent
from ..services.dhan_postback import record_dhan_postback
from ..services.debug_candles import recent_candles_summary
from ..services.broker_provider_store import (
    read_runtime_broker_provider,
    write_runtime_broker_provider,
)
from ..services.order_execution.broker_factory import broker_execution_provider, build_execution_service

system_bp = Blueprint("system", __name__)


@system_bp.get("/system/status")
def system_status():
    orchestrator = current_app.extensions.get("trading_orchestrator")
    latest_event = SystemEvent.query.order_by(SystemEvent.event_time.desc()).first()
    cfg = dict(current_app.config)
    provider = broker_execution_provider(cfg)
    broker = build_execution_service(cfg)
    return jsonify(
        {
            "loop_running": bool(orchestrator and orchestrator.is_running),
            "state": orchestrator.current_state if orchestrator else "UNKNOWN",
            "broker": {
                "provider": provider,
                "enabled": broker.enabled(),
                "dry_run": broker.dry_run(),
            },
            "risk_limits": {
                "max_trades_per_day": current_app.config["MAX_TRADES_PER_DAY"],
            },
            "milestone3_fsm": {
                "last_cycle_states": getattr(orchestrator, "last_cycle_fsm", []) or [],
                "last_equity_mtm_inr": getattr(orchestrator, "last_equity_mtm_inr", None),
                "last_peak_equity_inr": getattr(orchestrator, "last_peak_equity_inr", None),
                "last_drawdown_pct": getattr(orchestrator, "last_drawdown_pct", None),
            }
            if orchestrator
            else None,
            "last_event": {
                "type": latest_event.event_type,
                "time": latest_event.event_time.isoformat(),
                "payload": latest_event.payload,
            }
            if latest_event
            else None,
        }
    )


def _refresh_runtime_broker_clients() -> None:
    orchestrator = current_app.extensions.get("trading_orchestrator")
    if orchestrator is None:
        return
    try:
        orchestrator._broker_health_by_symbol.clear()
    except Exception:
        pass


@system_bp.post("/system/run-once")
def run_once():
    orchestrator = current_app.extensions["trading_orchestrator"]
    orchestrator.run_once()
    return jsonify({"message": "Milestone 1 loop executed once."})


@system_bp.get("/system/broker/provider")
def broker_provider_status():
    cfg = dict(current_app.config)
    stored = read_runtime_broker_provider()
    provider = broker_execution_provider(cfg)
    broker = build_execution_service(cfg)
    return jsonify(
        {
            "provider": provider,
            "provider_source": stored.get("provider_source") or "config",
            "updated_at_utc": stored.get("updated_at_utc"),
            "available_providers": ["kite", "dhan", "upstox"],
            "enabled": broker.enabled(),
            "dry_run": broker.dry_run(),
        }
    )


@system_bp.put("/system/broker/provider")
def update_broker_provider():
    payload = request.get_json(silent=True) or {}
    provider = str(payload.get("provider") or "").strip().lower()
    if not provider:
        return jsonify({"error": "provider is required"}), 400
    try:
        stored = write_runtime_broker_provider(provider)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    current_app.config["BROKER_EXECUTION_PROVIDER"] = provider
    _refresh_runtime_broker_clients()
    broker = build_execution_service(dict(current_app.config))
    return jsonify(
        {
            "ok": True,
            "provider": provider,
            "provider_source": stored.get("provider_source") or "runtime",
            "updated_at_utc": stored.get("updated_at_utc"),
            "enabled": broker.enabled(),
            "dry_run": broker.dry_run(),
        }
    )


@system_bp.get("/system/debug/recent-candles")
def debug_recent_candles():
    if not current_app.config.get("DEBUG_CANDLE_ENDPOINT"):
        return jsonify({"error": "not found"}), 404

    symbol = (request.args.get("symbol") or "").strip()
    if not symbol:
        return jsonify({"error": "symbol query parameter is required"}), 400
    if not is_allowed_underlying(symbol):
        return jsonify(
            {"error": f"Only {SUPPORTED_INSTRUMENTS_LABEL} is supported.", "symbol": symbol}
        ), 400

    timeframe = (request.args.get("timeframe") or "4h").strip()
    try:
        limit = int(request.args.get("limit", "26"))
    except ValueError:
        return jsonify({"error": "limit must be an integer"}), 400

    payload, err = recent_candles_summary(symbol, timeframe, limit)
    if err:
        msg, status = err
        return jsonify({"error": msg}), status
    return jsonify(payload)


def _event_json(row: SystemEvent) -> dict:
    return {
        "id": row.id,
        "event_type": row.event_type,
        "event_time": row.event_time.isoformat(),
        "payload": row.payload,
    }


@system_bp.get("/system/events")
def system_events():
    limit = int(request.args.get("limit", 30))
    rows = (
        SystemEvent.query.order_by(SystemEvent.event_time.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )
    return jsonify([_event_json(row) for row in rows])


@system_bp.get("/system/events/live")
def system_events_live():
    """Incremental feed for UI polling (new rows with id > after_id, oldest-first)."""
    try:
        after_id = int(request.args.get("after_id", "0"))
    except ValueError:
        return jsonify({"error": "after_id must be an integer"}), 400
    limit = min(int(request.args.get("limit", 50)), 100)
    rows = (
        SystemEvent.query.filter(SystemEvent.id > after_id)
        .order_by(SystemEvent.id.asc())
        .limit(limit)
        .all()
    )
    return jsonify([_event_json(row) for row in rows])


@system_bp.get("/system/broker/test")
def broker_test():
    """Verify broker credentials (Dhan/Upstox profile or Kite implied by enabled flag)."""
    cfg = dict(current_app.config)
    provider = broker_execution_provider(cfg)
    broker = build_execution_service(cfg)
    out: dict = {
        "provider": provider,
        "enabled": broker.enabled(),
        "dry_run": broker.dry_run(),
    }
    if provider == "dhan":
        out["api_base_url"] = cfg.get("DHAN_API_BASE_URL")
        if not broker.enabled():
            out["ok"] = False
            out["error"] = "Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN"
            return jsonify(out), 400
        from ..services.order_execution.dhan_execution import DhanExecutionService

        if isinstance(broker, DhanExecutionService):
            profile, ok = broker.fetch_profile_safe()
            out["profile_ok"] = ok
            out["profile"] = profile
            out["ok"] = ok
            return jsonify(out), 200 if ok else 502
    if provider == "upstox":
        out["api_base_url"] = cfg.get("UPSTOX_BASE_URL")
        out["hft_base_url"] = cfg.get("UPSTOX_HFT_BASE_URL")
        if not broker.enabled():
            out["ok"] = False
            out["error"] = "Set UPSTOX_API_KEY and UPSTOX_ACCESS_TOKEN"
            return jsonify(out), 400
        from ..services.order_execution.upstox_execution import UpstoxExecutionService

        if isinstance(broker, UpstoxExecutionService):
            profile, ok = broker.fetch_profile_safe()
            out["profile_ok"] = ok
            out["profile"] = profile
            is_sandbox = "api-sandbox.upstox.com" in str(cfg.get("UPSTOX_BASE_URL") or "").lower()
            if not ok and is_sandbox:
                out["ok"] = True
                out["note"] = "Sandbox profile endpoint may be unavailable; order APIs can still work."
                return jsonify(out), 200
            out["ok"] = ok
            return jsonify(out), 200 if ok else 502
    out["ok"] = broker.enabled() or broker.dry_run()
    out["note"] = "Kite: place a test order via Run cycle with KITE_ORDER_DRY_RUN=true"
    return jsonify(out)


@system_bp.get("/system/dhan/postback-setup")
def dhan_postback_setup():
    """How to wire Dhan order postbacks for real-time event logging."""
    base = (request.url_root or "").rstrip("/")
    postback_url = f"{base}/api/system/dhan/postback"
    secret_set = bool(current_app.config.get("DHAN_POSTBACK_SECRET"))
    return jsonify(
        {
            "postback_url": postback_url,
            "method": "POST",
            "content_type": "application/json",
            "secret_header": "X-DHAN-SECRET",
            "secret_configured": secret_set,
            "steps": [
                "Expose this server on HTTPS (e.g. ngrok) — Dhan must reach your URL.",
                f"In Dhan API / token settings, set Postback URL to: {postback_url}",
                "Set DHAN_POSTBACK_SECRET in .env to any long random string; send the same value as header X-DHAN-SECRET (optional but recommended).",
                "Place a sandbox order — Events page should show DHAN_ORDER_* within a few seconds.",
            ],
        }
    )


@system_bp.post("/system/dhan/postback")
def dhan_postback():
    """Receive Dhan order postbacks (configure URL in Dhan token / API key settings)."""
    payload = request.get_json(silent=True) or {}
    secret = current_app.config.get("DHAN_POSTBACK_SECRET", "")
    incoming = request.headers.get("X-DHAN-SECRET") or payload.get("secret") or ""
    if secret and incoming != secret:
        return jsonify({"error": "invalid postback secret"}), 403

    result = record_dhan_postback(payload)
    return jsonify(result)


@system_bp.get("/system/spec-vs-implementation")
def spec_vs_implementation():
    """
    Plain-text notes: where shipped backend differs from Version_1 / milestones wording.
    Same content as ``app.spec_vs_implementation`` module docstring (documentation in code).
    """
    from .. import spec_vs_implementation as svc

    return jsonify(
        {
            "module": "app.spec_vs_implementation",
            "notes": (svc.SPEC_VS_IMPLEMENTATION_NOTES or "").strip(),
        }
    )
