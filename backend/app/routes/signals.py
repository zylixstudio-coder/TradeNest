from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from ..extensions import db
from ..models import Candle, RegimeSnapshot
from ..services.order_execution.broker_factory import (
    broker_execution_provider,
    build_execution_service,
)
from ..services.order_execution.broker_helpers import approximate_day_unrealized_inr
from ..services.order_execution.greeks_gate import GreeksThresholds
from ..services.order_execution.kite_execution import configured_option_tradingsymbol
from ..services.order_execution.ledger_service import (
    count_open_positions,
    get_or_create_daily_ledger,
    ist_calendar_date,
    metrics_for_signal_engine,
)
from ..services.data_pipeline import DataPipeline
from ..services.order_execution.signal_engine import evaluate_trade_signal
from ..services.providers.factory import build_data_provider
from ..instrument_runtime import build_symbol_runtime_config
from ..timeframe_policy import resolve_timeframe_policy
from ..instrument_policy import SUPPORTED_INSTRUMENTS_LABEL, is_allowed_underlying
from ..services.regime_engine import RegimeDecision

signals_bp = Blueprint("signals", __name__)


@signals_bp.get("/signals/trade-preview")
def trade_signal_preview():
    """
    Read-only trade signal checklist using latest stored regime + entry timeframe candles.
    Uses daily ledger + open-position counts when DB tables exist.
    """
    symbol = (request.args.get("symbol") or "").strip()
    if not symbol:
        return jsonify({"error": "symbol query parameter is required"}), 400
    if not is_allowed_underlying(symbol):
        return jsonify(
            {"error": f"Only {SUPPORTED_INSTRUMENTS_LABEL} is supported.", "symbol": symbol}
        ), 400

    row = (
        RegimeSnapshot.query.filter_by(symbol=symbol.strip().upper())
        .order_by(RegimeSnapshot.snapshot_time.desc())
        .first()
    )
    if not row:
        return jsonify({"error": "No regime snapshot for symbol."}), 404

    decision = RegimeDecision(
        tier=row.tier,
        macro_direction=row.macro_direction,
        confirmation_passed=row.confirmation_passed,
        details=row.details or {},
    )

    candles = (
        Candle.query.filter_by(symbol=symbol, timeframe="5m", is_closed=True)
        .order_by(Candle.open_time.desc())
        .limit(current_app.config.get("BUFFER_SIZE", 100))
        .all()[::-1]
    )
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]
    closes = [float(c.close) for c in candles]

    now_utc = datetime.now(timezone.utc)
    cfg = dict(current_app.config)
    tz = cfg.get("APP_TIMEZONE", "Asia/Kolkata")
    symbol_u = symbol.strip().upper()
    cfg = build_symbol_runtime_config(cfg, symbol_u)
    tf_policy = resolve_timeframe_policy(cfg)
    entry_tf = tf_policy.base_atr_timeframe if tf_policy.base_atr_timeframe in {"5m", "10m"} else "5m"
    closes_15m: list[float] = []
    if tf_policy.use_15m:
        try:
            pipeline = DataPipeline(build_data_provider(cfg))
            pipeline.sync_timeframe(symbol_u, "15m", now_utc)
        except Exception:
            pass
        candles_15m = (
            Candle.query.filter_by(symbol=symbol_u, timeframe="15m", is_closed=True)
            .order_by(Candle.open_time.desc())
            .limit(40)
            .all()[::-1]
        )
        closes_15m = [float(c.close) for c in candles_15m]
    if entry_tf == "10m":
        try:
            pipeline = DataPipeline(build_data_provider(cfg))
            pipeline.sync_timeframe(symbol_u, "10m", now_utc)
        except Exception:
            pass
    entry_candles = (
        Candle.query.filter_by(symbol=symbol_u, timeframe=entry_tf, is_closed=True)
        .order_by(Candle.open_time.desc())
        .limit(current_app.config.get("BUFFER_SIZE", 100))
        .all()[::-1]
    )
    entry_highs = [float(c.high) for c in entry_candles]
    entry_lows = [float(c.low) for c in entry_candles]
    entry_closes = [float(c.close) for c in entry_candles]
    entry_volumes = [float(c.volume) for c in entry_candles]
    entry_open_times = [c.open_time for c in entry_candles]

    _g = cfg.get("V1_GREEN_DAY_GRADUAL_RESTORE", False)
    green_gradual = _g if isinstance(_g, bool) else str(_g).lower() == "true"
    ledger, _ = get_or_create_daily_ledger(
        db.session,
        now_utc,
        tz,
        symbol=symbol_u,
        default_starting_equity_inr=float(cfg.get("STARTING_EQUITY_INR", 1_000_000)),
        green_gradual_restore=green_gradual,
    )
    broker = build_execution_service(cfg)
    # Preview must stay fast: Dhan sandbox blocks/hangs on positions + CSV; Kite is optional.
    preview_light = str(cfg.get("TRADE_PREVIEW_SKIP_BROKER", "true")).lower() == "true"
    provider = broker_execution_provider(cfg)
    if preview_light or provider == "dhan":
        snap = None
        unreal = 0.0
        broker_preview_note = (
            "preview_uses_db_only_no_live_broker_positions"
            if provider == "dhan"
            else "preview_skips_broker_positions"
        )
    else:
        snap, _positions_ok = broker.fetch_positions_safe()
        unreal = approximate_day_unrealized_inr(snap)
        broker_preview_note = None
    open_n = count_open_positions(db.session, symbol=symbol_u)
    metrics = metrics_for_signal_engine(
        ledger,
        open_trades=open_n,
        estimated_exposure_inr=float(ledger.estimated_exposure_inr),
        unrealized_pnl_inr=unreal,
        default_equity_inr=float(cfg.get("STARTING_EQUITY_INR", 1_000_000)),
    )

    strike_mode = (cfg.get("TRADE_STRIKE_MODE") or cfg.get("MILESTONE2_STRIKE_MODE") or "auto").strip().lower()
    cal_date = ist_calendar_date(now_utc, tz)
    strike_step = int(cfg.get("NIFTY_STRIKE_STEP", 50))
    gthresh = GreeksThresholds.from_app_config(cfg)
    _skip = cfg.get("V1_GREEKS_SKIP_IF_MISSING", True)
    skip_greeks_missing = _skip if isinstance(_skip, bool) else str(_skip).lower() == "true"

    def fetch_greeks(side: str):
        if preview_light or provider == "dhan":
            return None, None
        if strike_mode == "manual":
            sym = configured_option_tradingsymbol(cfg, side)
            if not sym:
                return None, None
            return broker.quote_greeks(f"NFO:{sym}"), sym
        if not broker.enabled():
            return None, None
        spot_source = entry_closes if entry_closes else closes
        spot = float(spot_source[-1])
        gdict, sym, _det = broker.select_nifty_option_version1(
            spot,
            side,
            decision.tier,
            gthresh,
            cal_date,
            strike_step=strike_step,
            skip_if_missing=skip_greeks_missing,
        )
        return gdict, sym

    ev = evaluate_trade_signal(
        decision,
        highs,
        lows,
        closes,
        now_utc,
        tz,
        cfg,
        trades_today=metrics["trades_today"],
        open_trades=metrics["open_trades"],
        portfolio_exposure_pct=metrics["portfolio_exposure_pct"],
        day_pnl_pct=metrics["day_pnl_pct"],
        consecutive_red_days=metrics["consecutive_red_days"],
        loss_trades_today=metrics["loss_trades_today"],
        fetch_option_greeks=fetch_greeks,
        closes_15m=closes_15m,
        entry_highs=entry_highs,
        entry_lows=entry_lows,
        entry_closes=entry_closes,
        entry_volumes=entry_volumes,
        entry_open_times=entry_open_times,
        entry_timeframe=entry_tf,
    )

    return jsonify(
        {
            "symbol": symbol,
            "regime_snapshot_time": row.snapshot_time.isoformat(),
            "all_passed": ev.all_passed,
            "proposed_side": ev.proposed_side,
            "atr_5m": ev.atr_5m,
            "atr_entry": ev.atr_entry,
            "entry_timeframe": ev.entry_timeframe,
            "time_risk_multiplier": ev.time_risk_multiplier,
            "time_band": ev.time_band,
            "daily_risk_multiplier": ev.daily_risk_multiplier,
            "effective_risk_fraction": ev.effective_risk_fraction,
            "max_stop_atr_cap": ev.max_stop_atr_cap,
            "trade_plan": ev.trade_plan,
            "selected_option_tradingsymbol": ev.selected_option_tradingsymbol,
            "steps": ev.steps,
            "note": ev.note,
            "trade_strike_mode": strike_mode,
            "ledger_trades_today": metrics["trades_today"],
            "ledger_open_trades": metrics["open_trades"],
            "ledger_loss_trades_today": metrics["loss_trades_today"],
            "ledger_exposure_pct": metrics["portfolio_exposure_pct"],
            "ledger_day_pnl_pct": metrics["day_pnl_pct"],
            "consecutive_red_days": metrics["consecutive_red_days"],
            "broker_preview_note": broker_preview_note,
        }
    )


@signals_bp.get("/signals/milestone2-preview")
def milestone2_preview_alias():
    """Deprecated alias for ``/signals/trade-preview``."""
    return trade_signal_preview()
