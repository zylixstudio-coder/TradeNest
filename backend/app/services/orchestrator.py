from __future__ import annotations

# Documented gaps vs Version_1 / milestones: ``app.spec_vs_implementation``;
# HTTP: GET /api/system/spec-vs-implementation

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask
from sqlalchemy import inspect

try:
    from kiteconnect.exceptions import TokenException
except ImportError:

    class TokenException(Exception):
        """Placeholder if kiteconnect is not installed."""

        pass

from ..extensions import db
from ..instrument_policy import normalize_underlying_symbols
from ..instrument_profiles import get_instrument_profile
from ..models import Position, RegimeSnapshot, RegimeState, SystemEvent
from .bot_fsm import CycleBookendFsm
from .buffers import CandleBufferManager
from .clock import floor_to_five_minutes, should_run_five_minute_cycle
from .data_pipeline import DataPipeline
from .indicators import atr
from ..instrument_runtime import build_symbol_runtime_config
from .providers import build_data_provider
from ..timeframe_policy import resolve_timeframe_policy
from .regime_engine import RegimeDecision, RegimeEngine
from .order_execution.broker_factory import (
    build_execution_service,
    execution_order_product,
    execution_rejects_non_intraday,
)
from .order_execution.broker_health import BrokerHealthTracker
from .order_execution.broker_helpers import approximate_day_unrealized_inr, reconcile_db_vs_broker_open
from .order_execution.broker_types import BrokerExecutionService
from .order_execution.exit_engine import evaluate_exit_version1
from .order_execution.greeks_gate import GreeksThresholds
from .order_execution.kite_execution import configured_option_tradingsymbol
from .order_execution.strike_resolver import find_tradingsymbol, nearest_option_expiry, strike_ladder_version1
from .order_execution.ledger_service import (
    apply_close_trade,
    apply_open_trade,
    count_open_positions,
    get_or_create_daily_ledger,
    ist_calendar_date,
    mark_to_market_equity_inr,
    metrics_for_signal_engine,
    risk_budget_inr,
    touch_peak_drawdown,
)
from .order_execution.position_sizing import lots_from_version1_equity_risk, quantity_lots_after_drawdown
from .order_execution.risk_stack import effective_max_trades_per_day
from .order_execution.signal_engine import evaluate_trade_signal
from .order_execution.strategy_params import StrategyParams
from .order_execution.time_sessions import market_from_app_config, session_allowed
from .order_execution.version1_spec import Version1TradingParams
from .order_execution.streak_lot_sizing import (
    count_consecutive_wins_from_last_closed,
    lots_from_win_streak,
)
from .order_execution.version1_compound import (
    compound_extra_lots_for_sizing,
    maybe_step_v1_compound_after_close,
)
from .trade_audit_log import trade_audit_close_payload, trade_audit_open_payload


def _display_signal_level_snapshot(
    *,
    symbol: str,
    cycle_time: datetime,
    cfg: dict,
    broker_svc: BrokerExecutionService,
    fallback_level: float | None,
) -> tuple[float | None, str, str | None]:
    """
    Prefer a live broker quote for the displayed signal level, then fall back to the
    latest closed candle close used by the entry stack.
    """
    live_symbol: str | None = None
    source = "bar_close_5m"
    level = fallback_level

    profile = get_instrument_profile(symbol)
    market = str(profile.market or "").strip().upper()
    tz = str(cfg.get("APP_TIMEZONE", "Asia/Kolkata"))
    cal_date = ist_calendar_date(cycle_time, tz)

    if market == "NSE":
        if symbol.strip().upper() == "NIFTY":
            live_symbol = "NSE:NIFTY 50"
        elif symbol.strip().upper() == "SENSEX":
            live_symbol = "BSE:SENSEX"
    elif market == "BSE":
        live_symbol = "BSE:SENSEX"
    else:
        resolver = getattr(broker_svc, "resolve_future_tradingsymbol", None)
        if callable(resolver):
            fut_symbol = (resolver(symbol, cal_date) or "").strip()
            if fut_symbol:
                live_symbol = f"{profile.broker_order_exchange}:{fut_symbol}"

    quote_fn = getattr(broker_svc, "quote_last_price_inr", None)
    if live_symbol and callable(quote_fn):
        try:
            live_level = quote_fn(live_symbol)
        except Exception:
            live_level = None
        if live_level is not None:
            return float(live_level), "live_quote", live_symbol

    return level, source, live_symbol


# When ``LOG_OPERATIONAL_SYSTEM_EVENTS`` is false, only these are written to ``system_events``.
_DB_TRADE_AND_FAILURE_EVENT_TYPES = frozenset(
    {
        "TRADE_OPEN_REQUEST",
        "TRADE_POSITION_OPENED",
        "TRADE_POSITION_CLOSED",
        "TRADE_CLOSE_FAILED",
        "TRADE_SKIP_OPEN",
        "TRADE_OPEN_FAILED",
        "REGIME_CYCLE_SYMBOL_FAILED",
    }
)


class TradingOrchestrator:
    def __init__(self, app: Flask) -> None:
        self.app = app
        self.logger = logging.getLogger("trading_bot")
        self.logger.setLevel(app.config["LOG_LEVEL"])
        self.regime_engine = RegimeEngine()
        self.buffers = CandleBufferManager(maxlen=app.config["BUFFER_SIZE"])
        self.is_running = False
        self.current_state = "IDLE"
        self._last_loop_cycle_close: datetime | None = None
        self._thread: threading.Thread | None = None
        self._cycle_lock = threading.Lock()
        self._pipelines: dict[str, DataPipeline] = {}
        self._broker_health_by_symbol: dict[str, BrokerHealthTracker] = {}
        _fsm_strict = app.config.get("MILESTONE3_FSM_STRICT", False)
        if not isinstance(_fsm_strict, bool):
            _fsm_strict = str(_fsm_strict).lower() == "true"
        self._cycle_fsm_guard = CycleBookendFsm(strict=_fsm_strict)
        self.last_cycle_fsm: list[str] = []
        self.last_equity_mtm_inr: float | None = None
        self.last_peak_equity_inr: float | None = None
        self.last_drawdown_pct: float | None = None
        self._daily_lock_event_date = None
        self._cycle_fsm: list[str] = []
        self._last_mark_equity: float | None = None

    def _symbol_cfg(self, symbol: str) -> dict:
        return build_symbol_runtime_config(dict(self.app.config), symbol)

    def _symbol_pipeline(self, symbol: str) -> DataPipeline:
        key = symbol.strip().upper()
        pipeline = self._pipelines.get(key)
        if pipeline is None:
            pipeline = DataPipeline(provider=build_data_provider(self._symbol_cfg(key)))
            self._pipelines[key] = pipeline
        return pipeline

    def _symbol_broker_health(self, symbol: str) -> BrokerHealthTracker:
        key = symbol.strip().upper()
        tracker = self._broker_health_by_symbol.get(key)
        if tracker is None:
            tracker = BrokerHealthTracker(
                freeze_after_failures=int(self.app.config.get("BROKER_FREEZE_AFTER_FAILURES", 3))
            )
            self._broker_health_by_symbol[key] = tracker
        return tracker

    def _should_persist_system_event(self, event_type: str) -> bool:
        if self.app.config.get("LOG_OPERATIONAL_SYSTEM_EVENTS", True):
            return True
        return event_type in _DB_TRADE_AND_FAILURE_EVENT_TYPES

    def start_if_enabled(self) -> None:
        if not self.app.config["ENABLE_LOOP"]:
            self.logger.info("Trading loop is disabled (ENABLE_LOOP=false).")
            return
        if not self._runtime_schema_ready():
            self.logger.warning(
                "Trading loop disabled until runtime migration is applied (missing symbol-scoped ledger columns)."
            )
            return
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run_forever, daemon=True)
        self._thread.start()
        self.logger.info("Trading orchestrator started.")

    def _runtime_schema_ready(self) -> bool:
        try:
            with self.app.app_context():
                insp = inspect(db.engine)
                ledger_cols = {col["name"] for col in insp.get_columns("daily_trading_ledgers")}
                runtime_cols = {col["name"] for col in insp.get_columns("bot_runtime_state")}
        except Exception:
            return False
        return "symbol" in ledger_cols and "symbol" in runtime_cols

    def run_once(self) -> None:
        with self.app.app_context():
            cycle_close = floor_to_five_minutes(datetime.now(timezone.utc))
            self._run_cycle(cycle_close)

    def _run_forever(self) -> None:
        with self.app.app_context():
            while self.is_running:
                now = datetime.now(timezone.utc)
                should_run, cycle_close = should_run_five_minute_cycle(now, self._last_loop_cycle_close)
                if should_run:
                    self._run_cycle(cycle_close)
                    self._last_loop_cycle_close = cycle_close
                time.sleep(self.app.config["LOOP_POLL_SECONDS"])

    def _run_cycle(self, cycle_time: datetime) -> None:
        raw_symbols = self.app.config.get("SYMBOLS", [])
        if isinstance(raw_symbols, str):
            symbols = normalize_underlying_symbols([part for part in raw_symbols.split(",") if part.strip()])
        else:
            symbols = normalize_underlying_symbols(list(raw_symbols or []))
        if not symbols:
            return

        with self._cycle_lock:
            self._cycle_fsm_guard.begin_regime_cycle()
            self.current_state = "REGIME_UPDATE"
            self._cycle_fsm = ["REGIME_UPDATE"]
            self._last_mark_equity = None
            try:
                threads: list[threading.Thread] = []
                for symbol in symbols:
                    thread = threading.Thread(
                        target=self._process_symbol_cycle,
                        args=(symbol, cycle_time),
                        daemon=True,
                    )
                    threads.append(thread)
                    thread.start()
                for thread in threads:
                    thread.join()
            finally:
                self._finalize_cycle_summary(cycle_time)
                self._cycle_fsm_guard.end_regime_cycle()
                self.current_state = "IDLE"
                self._log_event("REGIME_CYCLE_COMPLETED", {"cycle_time": cycle_time.isoformat(), "symbols": symbols})

    def _process_symbol_cycle(self, symbol: str, cycle_time: datetime) -> None:
        with self.app.app_context():
            broker_health: BrokerHealthTracker | None = None
            try:
                cfg = self._symbol_cfg(symbol)
                pipeline = self._symbol_pipeline(symbol)
                broker_health = self._symbol_broker_health(symbol)
                state = self._get_or_create_state(symbol)
                if state.last_5m_close_time and state.last_5m_close_time >= cycle_time:
                    return
                self._sync_symbol_data(symbol, cycle_time, pipeline=pipeline, cfg=cfg)
                decision, latest_macro_open_time = self._classify_symbol(symbol, state, cycle_time, pipeline=pipeline, cfg=cfg)
                reason = (decision.details or {}).get("reason")
                if (
                    reason != "insufficient_candles"
                    and not str(reason).startswith("strict_")
                    and latest_macro_open_time is not None
                ):
                    state.last_regime_classification_4h_open_time = latest_macro_open_time
                if not str(reason).startswith("strict_"):
                    self._persist_snapshot(symbol, cycle_time, decision)
                self._maybe_evaluate_trades(
                    symbol,
                    cycle_time,
                    decision,
                    cfg=cfg,
                    pipeline=pipeline,
                    broker_health=broker_health,
                )
                state.active_tier = decision.tier
                state.active_direction = decision.macro_direction
                state.last_4h_open_time = latest_macro_open_time
                state.last_5m_close_time = cycle_time
                state.updated_at = datetime.now(timezone.utc)
                db.session.commit()
            except TokenException as exc:
                db.session.rollback()
                if broker_health is not None:
                    broker_health.failure()
                self.logger.error(
                    "Kite auth failed for %s (%s). Fix KITE_API_KEY + KITE_ACCESS_TOKEN "
                    "(Zerodha access tokens expire each morning). Set valid KITE_API_KEY + KITE_ACCESS_TOKEN.",
                    symbol,
                    exc,
                )
                try:
                    self._log_event(
                        "REGIME_CYCLE_SYMBOL_FAILED",
                        {
                            "symbol": symbol,
                            "error": str(exc),
                            "error_type": "TokenException",
                            "hint": "Invalid or expired Kite api_key/access_token",
                        },
                    )
                except Exception:
                    self.logger.exception("Failed to log REGIME_CYCLE_SYMBOL_FAILED event")
            except Exception:
                db.session.rollback()
                if broker_health is not None:
                    broker_health.failure()
                self.logger.exception("REGIME_CYCLE_FAILED symbol=%s", symbol)
                try:
                    self._log_event(
                        "REGIME_CYCLE_SYMBOL_FAILED",
                        {"symbol": symbol, "error_type": "Exception"},
                    )
                except Exception:
                    self.logger.exception("Failed to log REGIME_CYCLE_SYMBOL_FAILED event")

    def _sync_symbol_data(
        self,
        symbol: str,
        cycle_time: datetime,
        *,
        pipeline: DataPipeline,
        cfg: dict,
    ) -> None:
        retry_on_gap = cfg.get("DATA_SYNC_RETRY_ON_GAP", True)
        if not isinstance(retry_on_gap, bool):
            retry_on_gap = str(retry_on_gap).lower() == "true"
        policy = resolve_timeframe_policy(cfg)
        for timeframe in policy.sync_timeframes():
            count = pipeline.sync_timeframe(symbol, timeframe, cycle_time)
            quality = pipeline.assess_data_quality(symbol, timeframe)
            if not quality["ok"] and retry_on_gap:
                count = pipeline.sync_timeframe(symbol, timeframe, cycle_time)
                quality = pipeline.assess_data_quality(symbol, timeframe)
            if not quality["ok"]:
                self._log_event(
                    "DATA_QUALITY_WARNING",
                    {
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "gaps": quality["gaps"],
                        "late_seconds": quality["late_seconds"],
                        "reason": quality["reason"],
                    },
                )
            self._log_event(
                "DATA_SYNC",
                {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "candles_synced": count,
                    "gaps": quality["gaps"],
                    "late_seconds": quality["late_seconds"],
                },
            )

    def _load_regime_candles(
        self,
        symbol: str,
        timeframe: str,
        cycle_time: datetime,
        count: int = 10,
        *,
        pipeline: DataPipeline,
    ):
        db_rows = pipeline.get_recent_candles(symbol, timeframe, count)
        candles = db_rows
        source = f"db_{timeframe}_after_sync"
        if len(candles) < 3:
            live = pipeline.provider.fetch_closed_candles(symbol, timeframe, count, cycle_time)
            if len(live) > len(candles):
                candles = live
                source = f"kite_live_{timeframe}_macro"
        return candles, source

    def _classify_symbol(
        self,
        symbol: str,
        state: RegimeState,
        cycle_time: datetime,
        *,
        pipeline: DataPipeline | None = None,
        cfg: dict | None = None,
    ):
        cfg = cfg or dict(self.app.config)
        pipeline = pipeline or getattr(self, "pipeline", None) or self._symbol_pipeline(symbol)
        policy = resolve_timeframe_policy(cfg)
        candles_5m = pipeline.get_recent_candles(symbol, "5m", int(cfg["BUFFER_SIZE"]))
        self.buffers.push_many(symbol, "5m", candles_5m)

        tf_candles: dict[str, list] = {}
        tf_sources: dict[str, str] = {}
        for tf in policy.regime_timeframes():
            rows, source = self._load_regime_candles(symbol, tf, cycle_time, pipeline=pipeline)
            tf_candles[tf] = rows
            tf_sources[tf] = source
            self.buffers.push_many(symbol, tf, rows)
        # 10m ATR(14) needs at least 15 closed candles, so request more than the default regime window.
        rows, source = self._load_regime_candles(symbol, "10m", cycle_time, count=20, pipeline=pipeline)
        tf_candles["10m"] = rows
        tf_sources["10m"] = source
        self.buffers.push_many(symbol, "10m", rows)

        macro_tf = policy.macro_timeframe()
        atr_period = 14
        min_5m = atr_period + 1
        missing: list[str] = []
        if len(candles_5m) < min_5m:
            missing.append(f"5m={len(candles_5m)} need={min_5m}")
        for tf in policy.regime_timeframes():
            if len(tf_candles.get(tf, [])) < 3:
                missing.append(f"{tf}={len(tf_candles.get(tf, []))} need=3")
        if macro_tf is None:
            missing.append(
                "macro_source_disabled (enable V1_USE_4H_MACRO or V1_USE_2H_MACRO or V1_USE_1H_MACRO or V1_USE_1D_MACRO)"
            )

        if missing:
            self.logger.warning(
                "Insufficient history for %s (%s); emitting RANGE/TIER_3 placeholder. policy=%s",
                symbol,
                ", ".join(missing),
                policy.as_dict(),
            )
            hold_tf = policy.strict_regime_bar_timeframe(cfg) or macro_tf
            hold_rows = tf_candles.get(hold_tf, [])
            latest = hold_rows[-1].open_time if hold_rows else None
            placeholder_details: dict = {
                "reason": "insufficient_candles",
                "timeframe_policy": policy.as_dict(),
                "missing": missing,
            }
            if len(candles_5m) >= min_5m:
                placeholder_details["atr_5m"] = float(
                    atr(
                        [c.high for c in candles_5m],
                        [c.low for c in candles_5m],
                        [c.close for c in candles_5m],
                        period=atr_period,
                    )
                )
            return (
                RegimeDecision(
                    tier="TIER_3",
                    macro_direction="RANGE",
                    confirmation_passed=False,
                    details=placeholder_details,
                ),
                latest,
            )

        close_5m = [c.close for c in candles_5m]
        highs_5m = [c.high for c in candles_5m]
        lows_5m = [c.low for c in candles_5m]
        close_1h = [c.close for c in tf_candles["1h"]] if "1h" in tf_candles else None
        close_2h = [c.close for c in tf_candles["2h"]] if "2h" in tf_candles else None
        close_4h = [c.close for c in tf_candles["4h"]] if "4h" in tf_candles else None
        close_1d = [c.close for c in tf_candles["1d"]] if "1d" in tf_candles else None
        close_15m = [c.close for c in tf_candles["15m"]] if "15m" in tf_candles else None
        close_10m = [c.close for c in tf_candles["10m"]] if "10m" in tf_candles else None
        close_1m = [c.close for c in tf_candles["1m"]] if "1m" in tf_candles else None
        atr_10m = None
        candles_10m = tf_candles.get("10m", [])
        if len(candles_10m) >= atr_period + 1:
            atr_10m = atr(
                [c.high for c in candles_10m],
                [c.low for c in candles_10m],
                [c.close for c in candles_10m],
                period=atr_period,
            )

        strict_tf = policy.strict_regime_bar_timeframe(cfg)
        hold_tf = strict_tf or macro_tf
        hold_rows = tf_candles.get(hold_tf, []) if hold_tf else []
        latest_bar_open_time = hold_rows[-1].open_time if hold_rows else None
        strict_rows = tf_candles.get(strict_tf, []) if strict_tf else []
        latest_strict_open_time = strict_rows[-1].open_time if strict_rows else latest_bar_open_time
        if (
            strict_tf
            and latest_strict_open_time is not None
            and state.last_regime_classification_4h_open_time is not None
            and state.last_regime_classification_4h_open_time == latest_strict_open_time
        ):
            row = (
                RegimeSnapshot.query.filter_by(symbol=symbol)
                .order_by(RegimeSnapshot.snapshot_time.desc())
                .first()
            )
            if row is not None:
                dets = dict(row.details or {})
                dets["reason"] = f"strict_{strict_tf}_hold_same_bar"
                return (
                    RegimeDecision(
                        tier=row.tier,
                        macro_direction=row.macro_direction,
                        confirmation_passed=row.confirmation_passed,
                        details=dets,
                    ),
                    latest_strict_open_time,
                )

        atr_5m = atr(highs_5m, lows_5m, close_5m, period=atr_period)
        decision = self.regime_engine.classify(
            atr_5m=atr_5m,
            atr_10m=atr_10m,
            policy=policy,
            close_1h=close_1h,
            close_2h=close_2h,
            close_4h=close_4h,
            close_1d=close_1d,
            close_15m=close_15m,
            close_10m=close_10m,
            close_1m=close_1m,
        )
        if "4h" in tf_candles:
            decision.details["regime_candles_source"] = tf_sources.get("4h")
        if "2h" in tf_candles:
            decision.details["regime_candles_source_2h"] = tf_sources.get("2h")
        if "15m" in tf_candles:
            decision.details["regime_candles_source_15m"] = tf_sources.get("15m")
        decision.details["regime_candles_source_10m"] = tf_sources.get("10m")
        if "1m" in tf_candles:
            decision.details["regime_candles_source_1m"] = tf_sources.get("1m")
        return decision, latest_bar_open_time

    def _maybe_evaluate_trades(
        self,
        symbol: str,
        cycle_time: datetime,
        decision,
        *,
        cfg: dict,
        pipeline: DataPipeline,
        broker_health: BrokerHealthTracker,
    ) -> None:
        if not self.app.config.get("ENABLE_TRADE_EVAL"):
            return
        trade_policy = resolve_timeframe_policy(cfg)
        candles = self.buffers.get(symbol, "5m")
        if len(candles) < 5:
            return
        highs = [float(c.high) for c in candles]
        lows = [float(c.low) for c in candles]
        closes = [float(c.close) for c in candles]
        open_times_5m = [c.open_time for c in candles]
        hourly_highs: list[float] = []
        hourly_lows: list[float] = []
        hourly_open_times: list = []
        if trade_policy.use_1h:
            hourly_candles = pipeline.get_recent_candles(symbol, "1h", 50)
            hourly_highs = [float(c.high) for c in hourly_candles]
            hourly_lows = [float(c.low) for c in hourly_candles]
            hourly_open_times = [c.open_time for c in hourly_candles]
        closes_15m: list[float] = []
        if trade_policy.use_15m:
            candles_15m = pipeline.get_recent_candles(symbol, "15m", 40)
            closes_15m = [float(c.close) for c in candles_15m]
        tz = cfg.get("APP_TIMEZONE", "Asia/Kolkata")

        _g = cfg.get("V1_GREEN_DAY_GRADUAL_RESTORE", False)
        green_gradual = _g if isinstance(_g, bool) else str(_g).lower() == "true"
        ledger, session_created = get_or_create_daily_ledger(
            db.session,
            cycle_time,
            tz,
            symbol=symbol,
            default_starting_equity_inr=float(cfg.get("STARTING_EQUITY_INR", 1_000_000)),
            green_gradual_restore=green_gradual,
        )
        if session_created:
            self._log_event(
                "SESSION_DAY_OPENED",
                {
                    "session_date": str(ledger.session_date),
                    "starting_equity_inr": ledger.starting_equity_inr,
                },
            )

        broker_svc = build_execution_service(cfg)
        snap = None
        positions_ok = True
        was_frozen = broker_health.frozen
        if broker_svc.enabled():
            snap, positions_ok = broker_svc.fetch_positions_safe()
            if positions_ok:
                broker_health.success()
                if was_frozen:
                    self._log_event("BROKER_API_RECOVERED", {"symbol": symbol})
            else:
                broker_health.failure()
        unreal = approximate_day_unrealized_inr(snap)
        positions_available = not (
            isinstance(snap, dict) and bool(snap.get("positions_unavailable"))
        )
        default_eq = float(cfg.get("STARTING_EQUITY_INR", 1_000_000))
        ceq_for_logs = mark_to_market_equity_inr(ledger, unreal, default_eq)

        # Sandbox can accept orders without exposing positions; an empty placeholder is not flat inventory.
        if positions_available:
            qty_map = broker_svc.day_positions_net_qty_by_symbol(snap)
            for note in reconcile_db_vs_broker_open(db.session, qty_map):
                self.logger.warning("TRADE_RECONCILE %s", note)
                broker_health.failure()

        params_v1 = Version1TradingParams.from_app_config(cfg)
        self._manage_trade_exits(
            symbol,
            cycle_time,
            tz,
            cfg,
            ledger,
            highs,
            lows,
            closes,
            broker_svc,
            snap,
            params_v1,
            equity_mtm_inr=ceq_for_logs,
            unrealized_pnl_inr=unreal,
        )

        trade_enabled = cfg.get("TRADE_ENABLED", True)
        trade_enabled = trade_enabled if isinstance(trade_enabled, bool) else str(trade_enabled).lower() == "true"
        if not trade_enabled:
            self.logger.info("TRADE_SKIP_OPEN disabled by settings for %s", symbol)
            self._log_event("TRADE_SKIP_OPEN", {"symbol": symbol, "reason": "instrument_disabled"})
            return

        open_n = count_open_positions(db.session, symbol=symbol)
        metrics = metrics_for_signal_engine(
            ledger,
            open_trades=open_n,
            estimated_exposure_inr=float(ledger.estimated_exposure_inr),
            unrealized_pnl_inr=unreal,
            default_equity_inr=default_eq,
        )

        peak, _ = touch_peak_drawdown(db.session, ceq_for_logs, symbol=symbol)
        reduce_pct = float(cfg.get("V1_DRAWDOWN_REDUCE_LOT_PCT", 0.15))
        reset_pct = float(cfg.get("V1_DRAWDOWN_RESET_LOT_PCT", 0.25))
        default_lots = int(cfg.get("DEFAULT_QUANTITY_LOTS", 1))
        use_streak_lots = cfg.get("V1_STREAK_LOT_SIZING_ENABLED", False)
        use_streak_lots = (
            use_streak_lots if isinstance(use_streak_lots, bool) else str(use_streak_lots).lower() == "true"
        )
        compound_bonus = (
            0 if use_streak_lots else compound_extra_lots_for_sizing(db.session, cfg, symbol=symbol)
        )
        lot_sz = int(cfg.get("INDEX_LOT_SIZE", 75))
        use_risk = cfg.get("V1_USE_RISK_SIZED_LOTS", True)
        use_risk = use_risk if isinstance(use_risk, bool) else str(use_risk).lower() == "true"
        if use_streak_lots:
            use_risk = False
        max_risk_cap = int(cfg.get("V1_MAX_RISK_LOTS_CAP", 10))
        self._last_mark_equity = ceq_for_logs

        strike_mode = (cfg.get("TRADE_STRIKE_MODE") or cfg.get("TRADE_STRIKE_MODE") or "auto").strip().lower()
        instrument_mode = str(cfg.get("TRADE_INSTRUMENT_MODE", "options") or "options").strip().lower()
        if instrument_mode not in ("options", "futures"):
            instrument_mode = "options"
        future_symbol = str(cfg.get("TRADE_FUTURE_SYMBOL") or "").strip()
        cal_date = ist_calendar_date(cycle_time, tz)
        if instrument_mode == "futures" and not future_symbol:
            resolver = getattr(broker_svc, "resolve_future_tradingsymbol", None)
            if callable(resolver):
                future_symbol = (resolver(symbol, cal_date) or "").strip()
        broker_exchange = str(cfg.get("INSTRUMENT_BROKER_EXCHANGE") or "NFO").strip().upper()
        strike_step = int(cfg.get("NIFTY_STRIKE_STEP", 50))
        gthresh = GreeksThresholds.from_app_config(cfg)
        _skip = cfg.get("V1_GREEKS_SKIP_IF_MISSING", False)
        skip_greeks_missing = _skip if isinstance(_skip, bool) else str(_skip).lower() == "true"
        entry_tf = trade_policy.base_atr_timeframe if trade_policy.base_atr_timeframe in {"5m", "10m"} else "5m"
        entry_candles = pipeline.get_recent_candles(symbol, entry_tf, int(cfg["BUFFER_SIZE"]))
        entry_highs = [float(c.high) for c in entry_candles]
        entry_lows = [float(c.low) for c in entry_candles]
        entry_closes = [float(c.close) for c in entry_candles]
        entry_volumes = [float(c.volume) for c in entry_candles]
        entry_open_times = [c.open_time for c in entry_candles]
        option_spot = float(entry_closes[-1]) if entry_closes else (float(closes[-1]) if closes else 0.0)
        option_candidate_ladder: list[float] = []

        def fetch_greeks(side: str, tier_override: str | None = None):
            use_tier = tier_override or decision.tier
            if instrument_mode == "futures":
                # Futures mode bypasses option strike/greeks and uses a configured monthly NIFTY FUT.
                return None, (future_symbol or None)
            if strike_mode == "manual":
                sym = configured_option_tradingsymbol(cfg, side)
                if not sym:
                    return None, None
                return broker_svc.quote_greeks(f"NFO:{sym}"), sym
            if not broker_svc.enabled():
                return None, None
            spot_source = entry_closes if entry_closes else closes
            spot = float(spot_source[-1])
            gdict, sym, _det = broker_svc.select_nifty_option_version1(
                spot,
                side,
                use_tier,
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
            cycle_time,
            tz,
            cfg,
            trades_today=metrics["trades_today"],
            open_trades=metrics["open_trades"],
            portfolio_exposure_pct=metrics["portfolio_exposure_pct"],
            day_pnl_pct=metrics["day_pnl_pct"],
            consecutive_red_days=metrics["consecutive_red_days"],
            loss_trades_today=metrics["loss_trades_today"],
            fetch_option_greeks=fetch_greeks,
            open_times_5m=open_times_5m,
            hourly_highs=hourly_highs,
            hourly_lows=hourly_lows,
            hourly_open_times=hourly_open_times,
            closes_15m=closes_15m,
            entry_highs=entry_highs,
            entry_lows=entry_lows,
            entry_closes=entry_closes,
            entry_volumes=entry_volumes,
            entry_open_times=entry_open_times,
            entry_timeframe=entry_tf,
        )
        if ev.proposed_side:
            try:
                option_candidate_ladder = strike_ladder_version1(
                    ev.proposed_side,
                    option_spot,
                    ev.entry_tier or decision.tier,
                    strike_step,
                )
            except Exception:
                option_candidate_ladder = []

        option_candidate_symbols: list[str] = []
        if instrument_mode == "options" and strike_mode == "auto" and ev.proposed_side:
            try:
                rows = broker_svc.nfo_instrument_rows()
                profile = cfg.get("INSTRUMENT_PROFILE") or {}
                underlying = str(
                    profile.get("underlying_symbol") or profile.get("symbol") or symbol
                ).strip().upper()
                expiry = nearest_option_expiry(rows, cal_date, underlying_symbol=underlying)
                if expiry is not None:
                    typ = "CE" if ev.proposed_side.upper() == "LONG" else "PE"
                    for strike in option_candidate_ladder:
                        ts = find_tradingsymbol(
                            rows,
                            strike=strike,
                            instrument_type=typ,
                            expiry_d=expiry,
                            underlying_symbol=underlying,
                        )
                        if ts and ts not in option_candidate_symbols:
                            option_candidate_symbols.append(ts)
            except Exception:
                option_candidate_symbols = []

        def _is_margin_shortfall(raw: object) -> bool:
            text = ""
            if isinstance(raw, dict):
                text = str(raw.get("error") or raw.get("message") or raw.get("detail") or "")
            else:
                text = str(raw or "")
            text = text.lower()
            return "insufficient funds" in text or "margin required" in text

        risk_lots = default_lots
        if (
            use_risk
            and ev.effective_risk_fraction is not None
            and ev.trade_plan is not None
            and float(ev.trade_plan.get("risk_per_unit", 0) or 0) > 0
        ):
            risk_lots = lots_from_version1_equity_risk(
                ceq_for_logs,
                float(ev.effective_risk_fraction),
                float(ev.trade_plan["risk_per_unit"]),
                lot_sz,
                max_lots_cap=max_risk_cap,
            )
        elif not use_risk:
            risk_lots = default_lots

        streak_reason: str | None = None
        consecutive_wins = 0
        if use_streak_lots:
            baseline_lots, streak_reason = lots_from_win_streak(db.session, cfg, symbol=symbol)
            consecutive_wins = count_consecutive_wins_from_last_closed(db.session, symbol=symbol)
        else:
            baseline_lots = max(1, int(risk_lots if use_risk else default_lots) + int(compound_bonus))

        qty_lots, drawdown_pct, lot_reason = quantity_lots_after_drawdown(
            baseline_lots,
            peak_equity_inr=peak,
            current_equity_inr=ceq_for_logs,
            reduce_threshold_pct=reduce_pct,
            reset_threshold_pct=reset_pct,
        )
        payload = {
            "symbol": symbol,
            "cycle_time": cycle_time.isoformat(),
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
            "selected_option": ev.selected_option_tradingsymbol,
            "steps": ev.steps,
            "ledger_trades_today": metrics["trades_today"],
            "ledger_open_trades": metrics["open_trades"],
            "ledger_loss_trades_today": metrics["loss_trades_today"],
            "ledger_exposure_pct": metrics["portfolio_exposure_pct"],
            "ledger_day_pnl_pct": metrics["day_pnl_pct"],
            "consecutive_red_days": metrics["consecutive_red_days"],
            "broker_positions_ok": positions_ok,
            "broker_positions_available": positions_available,
            "broker_frozen": broker_health.frozen,
            "trade_strike_mode": strike_mode,
            "trade_instrument_mode": instrument_mode,
            "trade_future_symbol": future_symbol or None,
            "broker_exchange": broker_exchange,
            "peak_equity_inr": peak,
            "equity_mtm_inr": ceq_for_logs,
            "drawdown_pct": drawdown_pct,
            "effective_quantity_lots": qty_lots,
            "lot_sizing_reason": lot_reason,
            "v1_use_risk_sized_lots": use_risk,
            "v1_risk_derived_lots": risk_lots,
            "v1_compound_bonus_lots": compound_bonus,
            "v1_streak_lot_sizing_enabled": use_streak_lots,
            "v1_streak_lot_reason": streak_reason,
            "v1_consecutive_wins": consecutive_wins,
            "v1_baseline_lots_before_drawdown": baseline_lots,
            "strategy_mode": ev.strategy_mode,
            "market_day_type": ev.market_day_type,
            "entry_tier": ev.entry_tier,
        }
        self._log_event("TRADE_SIGNAL_EVAL", payload)
        if ev.all_passed:
            self._cycle_fsm.append("SIGNAL_READY")
            self._log_event("TRADE_SIGNAL_CANDIDATE", payload)
            self._try_open_trade(
                symbol,
                cycle_time,
                decision,
                ev,
                cfg,
                ledger,
                broker_svc,
                qty_lots=qty_lots,
                lot_sizing_reason=lot_reason,
                equity_mtm_inr=ceq_for_logs,
                drawdown_pct=drawdown_pct,
                    display_signal_level=float(closes[-1]),
            )

    def _manage_trade_exits(
        self,
        symbol: str,
        cycle_time: datetime,
        tz: str,
        cfg: dict,
        ledger,
        highs: list[float],
        lows: list[float],
        closes: list[float],
        broker_svc: BrokerExecutionService,
        snap: dict | None,
        params_v1: Version1TradingParams,
        equity_mtm_inr: float,
        unrealized_pnl_inr: float,
    ) -> None:
        if len(highs) < 26:
            return
        opens = Position.query.filter_by(symbol=symbol, status="OPEN").all()
        if not opens:
            return
        last_hi, last_lo, last_cx = highs[-1], lows[-1], closes[-1]
        lot_sz = int(cfg.get("INDEX_LOT_SIZE", 75))
        prod = execution_order_product(cfg)
        atr_now = atr(highs, lows, closes, period=params_v1.atr_period)
        allow_outside = cfg.get("V1_ALLOW_OUTSIDE_SESSION", False)
        allow_outside = allow_outside if isinstance(allow_outside, bool) else str(allow_outside).lower() == "true"
        session_market = market_from_app_config(cfg)
        strategy_params = StrategyParams.from_app_config(cfg)

        # Reconcile stale DB-open rows where broker eventually rejected/cancelled the entry.
        active_opens: list[Position] = []
        for pos in opens:
            status_lookup = getattr(broker_svc, "order_status_payload", None)
            should_check = (
                callable(status_lookup)
                and (broker_svc.broker_name() in {"dhan", "upstox"})
                and bool(pos.kite_order_id)
                and pos.avg_entry_price_inr is None
            )
            if not should_check:
                active_opens.append(pos)
                continue
            info = status_lookup(pos.kite_order_id)
            st = str((info or {}).get("order_status") or "").upper()
            if st not in {"REJECTED", "CANCELLED"}:
                active_opens.append(pos)
                continue

            budget = risk_budget_inr(float(pos.risk_per_unit), int(pos.quantity_lots), lot_sz)
            ledger.estimated_exposure_inr = max(0.0, float(ledger.estimated_exposure_inr) - float(budget))
            ledger.trades_opened_count = max(0, int(ledger.trades_opened_count) - 1)
            pos.status = "CLOSED"
            pos.closed_at_utc = datetime.now(timezone.utc)
            pos.exit_reason = "entry_rejected"
            pos.realized_pnl_inr = 0.0
            pos.r_multiple = 0.0
            pos.updated_at = datetime.now(timezone.utc)
            db.session.flush()
            self.logger.warning(
                "? ENTRY REJECTED AFTER SUBMIT | pos_id=%s | order_id=%s | status=%s | reason=%s",
                pos.id,
                pos.kite_order_id,
                st,
                (info or {}).get("order_status_reason"),
            )
            self._log_event(
                "TRADE_OPEN_FAILED",
                {
                    "symbol": symbol,
                    "side": pos.side,
                    "trade_instrument_mode": str(cfg.get("TRADE_INSTRUMENT_MODE") or "options").strip().lower(),
                    "option": pos.option_tradingsymbol,
                    "option_tradingsymbol": pos.option_tradingsymbol,
                    "quantity_lots": pos.quantity_lots,
                    "quantity_contracts": int(pos.quantity_lots) * lot_sz,
                    "broker": broker_svc.broker_name(),
                    "error": {
                        "error": "order_rejected_after_submit",
                        **(info or {}),
                    },
                },
            )

        opens = active_opens
        if not opens:
            return

        for pos in opens:
            ex = evaluate_exit_version1(
                side=pos.side,
                tier_at_entry=pos.tier_at_entry,
                entry_price=float(pos.entry_underlying_price),
                current_stop_price=float(pos.current_stop_price),
                target_price=float(pos.target_price),
                risk_per_unit=float(pos.risk_per_unit),
                trailing_armed=bool(pos.trailing_armed),
                entry_time_utc=pos.entry_time_utc,
                now_utc=cycle_time,
                bar_high=last_hi,
                bar_low=last_lo,
                bar_close=last_cx,
                highs_5m=highs,
                lows_5m=lows,
                closes_5m=closes,
                atr_5m=float(atr_now),
                params=params_v1,
                app_timezone=tz,
                enforce_end_of_session_exit=not allow_outside,
                session_market=session_market,
                strategy_params=strategy_params,
                universal_wait_minutes=int(
                    getattr(strategy_params, "universal_under_half_r_wait_minutes", 120)
                ),
                universal_min_r=float(
                    getattr(strategy_params, "universal_under_half_r_min_r", 0.5)
                ),
            )
            if ex.should_exit:
                instrument_symbol = pos.option_tradingsymbol
                qty = int(pos.quantity_lots) * lot_sz
                # The bot opens live option/future positions with BUY, so every close
                # request must unwind that entry with SELL.
                close_txn = "SELL"
                close_res = None
                close_success = False
                if instrument_symbol:
                    self.logger.info(
                        "?? TRADE CLOSE REQUEST | side=%s | txn=%s | symbol=%s | lots=%s | qty=%s",
                        pos.side,
                        close_txn,
                        instrument_symbol,
                        pos.quantity_lots,
                        qty,
                    )
                    close_res = broker_svc.place_market_option_order(
                        exchange=pos.option_exchange or "NFO",
                        tradingsymbol=instrument_symbol,
                        transaction_type=close_txn,
                        quantity=qty,
                        product=prod,
                    )
                    self.logger.info(
                        "?? TRADE CLOSE RESPONSE | txn=%s | symbol=%s | order_id=%s | dry_run=%s | raw=%s",
                        close_txn,
                        instrument_symbol,
                        close_res.order_id if close_res else None,
                        close_res.dry_run if close_res else None,
                        (close_res.raw if close_res else None),
                    )
                    if close_res and close_res.order_id:
                        close_success = True
                        self.logger.info(
                            "? TRADE CLOSE SUCCESS | txn=%s | symbol=%s | order_id=%s",
                            close_txn,
                            instrument_symbol,
                            close_res.order_id,
                        )
                    elif close_res and close_res.dry_run:
                        close_success = True
                        self.logger.info(
                            "?? TRADE CLOSE DRY-RUN | txn=%s | symbol=%s",
                            close_txn,
                            instrument_symbol,
                        )
                    else:
                        self.logger.error(
                            "? TRADE CLOSE FAILED | txn=%s | symbol=%s | raw=%s",
                            close_txn,
                            instrument_symbol,
                            (close_res.raw if close_res else None),
                        )
                if not close_success:
                    close_error = close_res.raw if close_res else {"error": "close_order_not_returned"}
                    self._log_event(
                        "TRADE_CLOSE_FAILED",
                        {
                            "symbol": symbol,
                            "position_id": pos.id,
                            "transaction": close_txn,
                            "option": pos.option_tradingsymbol,
                            "quantity_lots": pos.quantity_lots,
                            "quantity_contracts": qty,
                            "order_id": close_res.order_id if close_res else None,
                            "dry_run": close_res.dry_run if close_res else None,
                            "reason": ex.reason,
                            "broker": broker_svc.broker_name(),
                            "error": close_error,
                            "entry_level_price": float(pos.entry_underlying_price),
                            "exit_level_price": float(last_cx),
                            "side": pos.side,
                        },
                    )
                    continue
                avg_entry = pos.avg_entry_price_inr
                if avg_entry is None and pos.kite_order_id:
                    avg_entry = broker_svc.weighted_average_fill_price(pos.kite_order_id)
                avg_exit = broker_svc.weighted_average_fill_price(
                    close_res.order_id if close_res else None
                )
                if avg_exit is None and instrument_symbol:
                    avg_exit = broker_svc.day_position_average_price(snap, instrument_symbol)

                realized = self._position_realized_from_broker(snap, instrument_symbol)
                pnl_source = "broker_position" if realized is not None else None
                if avg_entry is not None and avg_exit is not None:
                    realized = (float(avg_exit) - float(avg_entry)) * float(qty)
                    pnl_source = "broker_fills"

                exit_order_id = close_res.order_id if close_res else None
                exit_dry_run = close_res.dry_run if close_res else None
                if realized is None and exit_dry_run:
                    realized = self._synthetic_dry_run_realized_pnl(
                        side=pos.side,
                        entry_underlying_price=float(pos.entry_underlying_price),
                        exit_underlying_price=float(last_cx),
                        quantity_contracts=qty,
                    )
                    pnl_source = "synthetic_underlying_dry_run"
                if realized is None:
                    self.logger.warning(
                        "TRADE_CLOSE_MISSING_PNL | symbol=%s | pos_id=%s | dry_run=%s | reason=%s",
                        symbol,
                        pos.id,
                        exit_dry_run,
                        ex.reason,
                    )

                budget = risk_budget_inr(float(pos.risk_per_unit), int(pos.quantity_lots), lot_sz)
                r_multiple = (
                    float(realized) / budget
                    if realized is not None and budget > 1e-9
                    else None
                )
                apply_close_trade(
                    db.session,
                    ledger,
                    risk_budget_inr_val=budget,
                    # Keep accounting neutral until an actual execution PnL is available.
                    realized_pnl_inr=float(realized) if realized is not None else 0.0,
                )
                pos.status = "CLOSED"
                pos.closed_at_utc = datetime.now(timezone.utc)
                pos.exit_reason = ex.reason
                if avg_entry is not None:
                    pos.avg_entry_price_inr = float(avg_entry)
                pos.realized_pnl_inr = float(realized) if realized is not None else None
                pos.net_day_pnl_inr = float(ledger.realized_pnl_inr)
                pos.r_multiple = float(r_multiple) if r_multiple is not None else None
                if avg_exit is not None:
                    pos.avg_exit_price_inr = float(avg_exit)
                pos.updated_at = datetime.now(timezone.utc)
                db.session.flush()
                default_eq = float(cfg.get("STARTING_EQUITY_INR", 1_000_000))
                ceq_after = mark_to_market_equity_inr(
                    ledger, unrealized_pnl_inr, default_eq
                )
                peak2, _dd2 = touch_peak_drawdown(db.session, ceq_after, symbol=symbol)
                comp_extra, compound_reason = maybe_step_v1_compound_after_close(
                    db.session,
                    cfg,
                    symbol=symbol,
                    equity_mtm_inr=ceq_after,
                    peak_equity_inr=peak2,
                )
                self._log_event(
                    "V1_COMPOUND_STEP",
                    {
                        "symbol": symbol,
                        "position_id": pos.id,
                        "compound_extra_lots": comp_extra,
                        "reason": compound_reason,
                        "equity_mtm_inr": ceq_after,
                        "peak_equity_inr": peak2,
                    },
                )
                self._cycle_fsm.append("TRADE_CLOSED")
                trade_min = self.app.config.get("TRADE_AUDIT_MINIMAL_PAYLOAD", True)
                if not isinstance(trade_min, bool):
                    trade_min = str(trade_min).lower() == "true"
                if trade_min:
                    closed_payload = trade_audit_close_payload(
                        entry_time_utc=pos.entry_time_utc,
                        tier_at_entry=pos.tier_at_entry,
                        risk_budget_inr=budget,
                        r_multiple=r_multiple,
                        equity_mtm_inr=ceq_after,
                        net_day_pnl_inr=float(ledger.realized_pnl_inr),
                        entry_level_price=float(pos.entry_underlying_price),
                        exit_level_price=float(last_cx),
                        reason=ex.reason,
                    )
                    closed_payload["realized_pnl_inr"] = realized
                    closed_payload["pnl_source"] = pnl_source
                    closed_payload["dry_run"] = exit_dry_run
                else:
                    closed_payload = {
                        "symbol": symbol,
                        "position_id": pos.id,
                        "transaction": close_txn,
                        "option": pos.option_tradingsymbol,
                        "quantity_lots": pos.quantity_lots,
                        "quantity_contracts": qty,
                        "order_id": exit_order_id,
                        "dry_run": exit_dry_run,
                        "reason": ex.reason,
                        "realized_pnl_inr": realized,
                        "avg_exit_price_inr": avg_exit,
                        "entry_time_utc": pos.entry_time_utc.isoformat(),
                        "tier_at_entry": pos.tier_at_entry,
                        "side": pos.side,
                        "risk_budget_inr": budget,
                        "r_multiple": r_multiple,
                        "equity_mtm_inr": ceq_after,
                        "net_day_pnl_inr": float(ledger.realized_pnl_inr),
                        "entry_level_price": float(pos.entry_underlying_price),
                        "exit_level_price": float(last_cx),
                        "pnl_source": pnl_source,
                    }
                self._log_event("TRADE_POSITION_CLOSED", closed_payload)
            elif ex.new_stop_price is not None:
                pos.current_stop_price = float(ex.new_stop_price)
                if ex.trailing_armed is not None:
                    pos.trailing_armed = bool(ex.trailing_armed)
                pos.updated_at = datetime.now(timezone.utc)
                db.session.flush()

    def _position_realized_from_broker(self, snap: dict | None, tradingsymbol: str | None) -> float | None:
        if not snap or not tradingsymbol:
            return None
        if snap.get("positions_unavailable"):
            return None
        day = snap.get("day") or []
        if not isinstance(day, list):
            return None
        for p in day:
            if isinstance(p, dict) and p.get("tradingsymbol") == tradingsymbol:
                try:
                    return float(p.get("pnl") or 0.0)
                except (TypeError, ValueError):
                    return None
        return None

    def _synthetic_dry_run_realized_pnl(
        self,
        *,
        side: str,
        entry_underlying_price: float,
        exit_underlying_price: float,
        quantity_contracts: int,
    ) -> float:
        if side == "LONG":
            points = float(exit_underlying_price) - float(entry_underlying_price)
        else:
            points = float(entry_underlying_price) - float(exit_underlying_price)
        return float(points) * float(quantity_contracts)

    def _fresh_ledger_for_order_gate(self, ledger):
        if getattr(ledger, "id", None) is not None:
            fresh = db.session.get(type(ledger), ledger.id)
            if fresh is not None:
                return fresh
        return ledger

    def _hard_order_cap_allows_open(
        self,
        *,
        symbol: str,
        cfg: dict,
        ledger,
        cycle_time: datetime,
    ) -> tuple[bool, str, dict]:
        db.session.flush()
        db.session.expire_all()
        fresh = self._fresh_ledger_for_order_gate(ledger)
        params = Version1TradingParams.from_app_config(cfg)
        max_day = effective_max_trades_per_day(
            int(getattr(fresh, "consecutive_red_days", 0)),
            int(cfg.get("MAX_TRADES_PER_DAY", 3)),
            params,
        )
        trades_today = int(getattr(fresh, "trades_opened_count", 0))
        loss_trades_today = int(getattr(fresh, "loss_trades_today", 0))
        max_losses = int(getattr(params, "max_loss_trades_per_day", 2))
        detail = {
            "symbol": symbol,
            "session_date": str(getattr(fresh, "session_date", "")),
            "cycle_time": cycle_time.isoformat(),
            "trades_today": trades_today,
            "max_trades_per_day": max_day,
            "loss_trades_today": loss_trades_today,
            "max_loss_trades_per_day": max_losses,
        }
        if max_day > 0 and trades_today > (2 * max_day):
            self.logger.critical("TRADE_CAP_BREACH | %s", detail)
            self._log_event("TRADE_CAP_BREACH", detail)
        if trades_today >= max_day:
            return False, "max_trades_per_day", detail
        if loss_trades_today >= max_losses:
            return False, "max_loss_trades_per_day", detail
        return True, "ok", detail

    def _try_open_trade(
        self,
        symbol: str,
        cycle_time: datetime,
        decision,
        ev,
        cfg: dict,
        ledger,
        broker_svc: BrokerExecutionService,
        *,
        qty_lots: int,
        lot_sizing_reason: str,
        equity_mtm_inr: float,
        drawdown_pct: float,
        display_signal_level: float | None = None,
        signal_level_source: str | None = None,
        signal_level_symbol: str | None = None,
    ) -> None:
        if not ev.proposed_side or not ev.trade_plan:
            return
        if count_open_positions(db.session, symbol=symbol) >= 1:
            self.logger.info("TRADE_SKIP_OPEN already open for %s", symbol)
            self._log_event("TRADE_SKIP_OPEN", {"symbol": symbol, "reason": "already_open"})
            return

        broker_health = self._symbol_broker_health(symbol)
        if broker_health.frozen:
            self.logger.warning("TRADE_SKIP_OPEN broker API freeze (§11 reconcile)")
            self._log_event("TRADE_SKIP_OPEN", {"symbol": symbol, "reason": "broker_frozen"})
            return

        instrument_mode = str(cfg.get("TRADE_INSTRUMENT_MODE", "options") or "options").strip().lower()
        if instrument_mode not in ("options", "futures"):
            instrument_mode = "options"
        strike_mode = str(cfg.get("TRADE_STRIKE_MODE", "auto") or "auto").strip().lower()
        if strike_mode not in ("auto", "manual"):
            strike_mode = "auto"
        strike_step = int(cfg.get("NIFTY_STRIKE_STEP", 50))
        instrument_symbol: str | None = None
        option_spot = float(display_signal_level if display_signal_level is not None else (ev.trade_plan or {}).get("entry_price") or 0.0)
        option_candidate_ladder: list[float] = []
        option_candidate_symbols: list[str] = []
        if ev.proposed_side:
            try:
                option_candidate_ladder = strike_ladder_version1(
                    ev.proposed_side,
                    option_spot,
                    ev.entry_tier or decision.tier,
                    strike_step,
                )
            except Exception:
                option_candidate_ladder = []
        if instrument_mode == "options" and strike_mode == "auto" and ev.proposed_side:
            try:
                rows = broker_svc.nfo_instrument_rows()
                profile = cfg.get("INSTRUMENT_PROFILE") or {}
                underlying = str(
                    profile.get("underlying_symbol") or profile.get("symbol") or symbol
                ).strip().upper()
                cal_date = ist_calendar_date(cycle_time, str(cfg.get("APP_TIMEZONE", "Asia/Kolkata")))
                expiry = nearest_option_expiry(rows, cal_date, underlying_symbol=underlying)
                if expiry is not None:
                    typ = "CE" if ev.proposed_side.upper() == "LONG" else "PE"
                    for strike in option_candidate_ladder:
                        ts = find_tradingsymbol(
                            rows,
                            strike=strike,
                            instrument_type=typ,
                            expiry_d=expiry,
                            underlying_symbol=underlying,
                        )
                        if ts and ts not in option_candidate_symbols:
                            option_candidate_symbols.append(ts)
            except Exception:
                option_candidate_symbols = []
        open_txn = "BUY"
        broker_exchange = str(cfg.get("INSTRUMENT_BROKER_EXCHANGE") or "NFO").strip().upper()
        if instrument_mode == "futures":
            instrument_symbol = (ev.selected_option_tradingsymbol or cfg.get("TRADE_FUTURE_SYMBOL") or "").strip() or None
            if not instrument_symbol:
                resolver = getattr(broker_svc, "resolve_future_tradingsymbol", None)
                if callable(resolver):
                    cal_date = ist_calendar_date(cycle_time, str(cfg.get("APP_TIMEZONE", "Asia/Kolkata")))
                    instrument_symbol = (resolver(symbol, cal_date) or "").strip() or None
            open_txn = "BUY"
            if not instrument_symbol:
                self.logger.warning("TRADE_SKIP_OPEN no futures symbol (set TRADE_FUTURE_SYMBOL)")
                self._log_event(
                    "TRADE_SKIP_OPEN",
                    {
                        "symbol": symbol,
                        "reason": "no_future_symbol",
                        "side": ev.proposed_side,
                    },
                )
                return
        else:
            instrument_symbol = (ev.selected_option_tradingsymbol or "").strip() or configured_option_tradingsymbol(
                cfg, ev.proposed_side
            )
            if not instrument_symbol:
                self.logger.warning(
                    "TRADE_SKIP_OPEN no option symbol (auto/manual §12 resolution failed) | symbol=%s | side=%s | strike_mode=%s | instrument_mode=%s | tier=%s | entry_tf=%s | selected_option=%s | spot=%.2f | strike_step=%s | ladder=%s",
                    symbol,
                    ev.proposed_side,
                    strike_mode,
                    instrument_mode,
                    ev.entry_tier,
                    ev.entry_timeframe,
                    ev.selected_option_tradingsymbol,
                    option_spot,
                    strike_step,
                    [int(x) if float(x).is_integer() else x for x in option_candidate_ladder],
                )
                self._log_event(
                    "TRADE_SKIP_OPEN",
                    {
                        "symbol": symbol,
                        "reason": "no_option_symbol",
                        "side": ev.proposed_side,
                        "strike_mode": strike_mode,
                        "instrument_mode": instrument_mode,
                        "entry_tier": ev.entry_tier,
                        "entry_timeframe": ev.entry_timeframe,
                        "selected_option": ev.selected_option_tradingsymbol,
                        "option_spot": option_spot,
                        "strike_step": strike_step,
                        "option_candidate_ladder": [
                            int(x) if float(x).is_integer() else x for x in option_candidate_ladder
                        ],
                    },
                )
                return

        signal_level_price, signal_level_source, signal_level_symbol = _display_signal_level_snapshot(
            symbol=symbol,
            cycle_time=cycle_time,
            cfg=cfg,
            broker_svc=broker_svc,
            fallback_level=display_signal_level,
        )

        enforce = cfg.get("ENFORCE_REPLAY_GATE", False)
        enforce = enforce if isinstance(enforce, bool) else str(enforce).lower() == "true"
        if enforce:
            marker = str(cfg.get("REPLAY_GATE_MARKER_PATH") or "").strip()
            if not marker:
                marker = str(Path(__file__).resolve().parent.parent.parent / ".replay_gate_ok")
            if not Path(marker).is_file():
                self.logger.warning(
                    "TRADE_SKIP_OPEN replay gate enforced but marker missing (%s)", marker
                )
                self._log_event(
                    "TRADE_SKIP_OPEN",
                    {"symbol": symbol, "reason": "replay_gate_missing", "marker": marker},
                )
                return

        prod = execution_order_product(cfg)
        if execution_rejects_non_intraday(cfg):
            self.logger.warning(
                "TRADE_SKIP_OPEN product=%s (REJECT_NON_MIS_PRODUCT=true)", prod
            )
            self._log_event(
                "TRADE_SKIP_OPEN",
                {"symbol": symbol, "reason": "non_intraday_product", "order_product": prod},
            )
            return

        tz = cfg.get("APP_TIMEZONE", "Asia/Kolkata")
        _allow_out = cfg.get("V1_ALLOW_OUTSIDE_SESSION", False)
        allow_outside_session = (
            _allow_out if isinstance(_allow_out, bool) else str(_allow_out).lower() == "true"
        )
        sess_ok, sess_detail = session_allowed(
            cycle_time,
            str(tz),
            market=market_from_app_config(cfg),
            allow_outside_session=allow_outside_session,
        )
        if not sess_ok:
            self.logger.warning("TRADE_SKIP_OPEN outside NSE session (%s)", sess_detail)
            self._log_event(
                "TRADE_SKIP_OPEN",
                {
                    "symbol": symbol,
                    "reason": "market_closed",
                    "detail": sess_detail,
                },
            )
            return
        if allow_outside_session and sess_detail.startswith("outside_session_allowed"):
            self.logger.info(
                "TRADE_OPEN outside regular session (V1_ALLOW_OUTSIDE_SESSION) — sandbox/test path"
            )

        lot_sz = int(cfg.get("INDEX_LOT_SIZE", 75))
        qty_lots = max(1, int(qty_lots))
        qty = qty_lots * lot_sz

        tp = ev.trade_plan
        cap_ok, cap_reason, cap_detail = self._hard_order_cap_allows_open(
            symbol=symbol,
            cfg=cfg,
            ledger=ledger,
            cycle_time=cycle_time,
        )
        if not cap_ok:
            self.logger.warning("TRADE_SKIP_OPEN hard cap %s | %s", cap_reason, cap_detail)
            self._log_event(
                "TRADE_SKIP_OPEN",
                {
                    **cap_detail,
                    "reason": cap_reason,
                    "detail": "fresh_ledger_hard_order_cap",
                },
            )
            return

        action_emoji = "??" if open_txn == "BUY" else "??"
        self.logger.info(
            "%s TRADE OPEN REQUEST | mode=%s | side=%s | txn=%s | symbol=%s | lots=%s | qty=%s",
            action_emoji,
            instrument_mode,
            ev.proposed_side,
            open_txn,
            instrument_symbol,
            qty_lots,
            qty,
        )

        def _is_margin_shortfall(raw: object) -> bool:
            text = ""
            if isinstance(raw, dict):
                text = str(raw.get("error") or raw.get("message") or raw.get("detail") or "")
            else:
                text = str(raw or "")
            text = text.lower()
            return (
                "insufficient funds" in text
                or "margin required" in text
                or "not enough margin" in text
                or "margin available" in text
            )

        def _is_oi_block(raw: object) -> bool:
            text = ""
            if isinstance(raw, dict):
                text = str(raw.get("error") or raw.get("message") or raw.get("detail") or "")
            else:
                text = str(raw or "")
            text = text.lower()
            return (
                "open interest" in text
                or "oi being less than" in text
                or "market orders are blocked" in text
                or "mis market orders are blocked" in text
            )

        attempt_symbols: list[str] = [instrument_symbol]
        for sym in option_candidate_symbols:
            if sym not in attempt_symbols:
                attempt_symbols.append(sym)

        res = None
        final_symbol = instrument_symbol
        for attempt_idx, candidate_symbol in enumerate(attempt_symbols):
            final_symbol = candidate_symbol
            if attempt_idx == 0:
                self._log_event(
                    "TRADE_OPEN_REQUEST",
                    {
                        "symbol": symbol,
                        "side": ev.proposed_side,
                        "trade_instrument_mode": instrument_mode,
                        "option": candidate_symbol,
                        "option_tradingsymbol": candidate_symbol,
                        "quantity_lots": qty_lots,
                        "quantity_contracts": qty,
                        "transaction": open_txn,
                        "broker": broker_svc.broker_name(),
                        "request": {
                            "exchange": broker_exchange,
                            "tradingsymbol": candidate_symbol,
                            "transaction_type": open_txn,
                            "quantity": qty,
                            "product": prod,
                        },
                    },
                )
            else:
                self.logger.warning(
                    "TRADE_OPEN_RETRY | from=%s | to=%s | txn=%s | symbol=%s",
                    attempt_symbols[attempt_idx - 1],
                    candidate_symbol,
                    open_txn,
                    symbol,
                )
                self._log_event(
                    "TRADE_OPEN_RETRY",
                    {
                        "symbol": symbol,
                        "side": ev.proposed_side,
                        "trade_instrument_mode": instrument_mode,
                        "from_option": attempt_symbols[attempt_idx - 1],
                        "to_option": candidate_symbol,
                        "quantity_lots": qty_lots,
                        "quantity_contracts": qty,
                        "transaction": open_txn,
                        "broker": broker_svc.broker_name(),
                        "request": {
                            "exchange": broker_exchange,
                            "tradingsymbol": candidate_symbol,
                            "transaction_type": open_txn,
                            "quantity": qty,
                            "product": prod,
                        },
                    },
                )

            res = broker_svc.place_market_option_order(
                exchange=broker_exchange,
                tradingsymbol=candidate_symbol,
                transaction_type=open_txn,
                quantity=qty,
                product=prod,
            )
            self.logger.info(
                "?? TRADE OPEN RESPONSE | txn=%s | symbol=%s | order_id=%s | dry_run=%s | raw=%s",
                open_txn,
                candidate_symbol,
                res.order_id,
                res.dry_run,
                res.raw,
            )
            if res.order_id:
                self.logger.info(
                    "? TRADE OPEN SUCCESS | txn=%s | symbol=%s | order_id=%s",
                    open_txn,
                    candidate_symbol,
                    res.order_id,
                )
                break
            if res.dry_run:
                self.logger.info(
                    "?? TRADE OPEN DRY-RUN | txn=%s | symbol=%s",
                    open_txn,
                    candidate_symbol,
                )
                break
            if attempt_idx < len(attempt_symbols) - 1:
                if _is_margin_shortfall(res.raw):
                    self.logger.warning(
                        "TRADE_OPEN_RETRY_MARGIN_SHORTFALL | txn=%s | symbol=%s | raw=%s",
                        open_txn,
                        candidate_symbol,
                        res.raw,
                    )
                    continue
                if _is_oi_block(res.raw):
                    self.logger.warning(
                        "TRADE_OPEN_RETRY_OI_BLOCK | txn=%s | symbol=%s | raw=%s",
                        open_txn,
                        candidate_symbol,
                        res.raw,
                    )
                    continue
            self.logger.error(
                "? TRADE OPEN FAILED | txn=%s | symbol=%s | raw=%s",
                open_txn,
                candidate_symbol,
                res.raw,
            )
            break

        if res is None:
            broker_health.failure()
            self.logger.warning("TRADE_OPEN_FAILED {'error': 'no order response'}")
            self._log_event(
                "TRADE_OPEN_FAILED",
                {
                    "symbol": symbol,
                    "side": ev.proposed_side,
                    "trade_instrument_mode": instrument_mode,
                    "option": final_symbol,
                    "option_tradingsymbol": final_symbol,
                    "quantity_lots": qty_lots,
                    "quantity_contracts": qty,
                    "broker": broker_svc.broker_name(),
                    "error": {"error": "no order response"},
                    "attempted_options": attempt_symbols,
                },
            )
            return
        if not res.dry_run and res.order_id is None:
            broker_health.failure()
            self.logger.warning("TRADE_OPEN_FAILED %s", res.raw)
            self._log_event(
                "TRADE_OPEN_FAILED",
                {
                    "symbol": symbol,
                    "side": ev.proposed_side,
                    "trade_instrument_mode": instrument_mode,
                    "option": final_symbol,
                    "option_tradingsymbol": final_symbol,
                    "quantity_lots": qty_lots,
                    "quantity_contracts": qty,
                    "broker": broker_svc.broker_name(),
                    "error": res.raw,
                    "attempted_options": attempt_symbols,
                },
            )
            return

        avg_px = broker_svc.weighted_average_fill_price(res.order_id)
        budget = risk_budget_inr(float(tp["risk_per_unit"]), qty_lots, lot_sz)
        apply_open_trade(db.session, ledger, risk_budget_inr_val=budget)

        pos = Position(
            symbol=symbol,
            side=ev.proposed_side,
            status="OPEN",
            tier_at_entry=ev.entry_tier or decision.tier,
            entry_time_utc=cycle_time,
            entry_underlying_price=float(tp["entry_price"]),
            quantity_lots=qty_lots,
            initial_stop_price=float(tp["stop_price"]),
            current_stop_price=float(tp["stop_price"]),
            target_price=float(tp["target_price"]),
            risk_per_unit=float(tp["risk_per_unit"]),
            option_tradingsymbol=final_symbol,
            option_exchange=broker_exchange,
            kite_order_id=res.order_id,
            avg_entry_price_inr=float(avg_px) if avg_px is not None else None,
            trailing_armed=False,
            extreme_price_since_entry=float(tp["entry_price"]),
        )
        db.session.add(pos)
        db.session.flush()
        signal_level_time_utc = datetime.now(timezone.utc).isoformat()
        self.logger.info(
            "TRADE_SIGNAL_LEVEL | price=%s | source=%s | symbol=%s | time_utc=%s",
            signal_level_price,
            signal_level_source,
            signal_level_symbol,
            signal_level_time_utc,
        )
        trade_min = self.app.config.get("TRADE_AUDIT_MINIMAL_PAYLOAD", True)
        if not isinstance(trade_min, bool):
            trade_min = str(trade_min).lower() == "true"
        if trade_min:
            opened_payload = trade_audit_open_payload(
                entry_time_utc=cycle_time,
                tier_at_entry=ev.entry_tier or decision.tier,
                risk_budget_inr=budget,
                equity_mtm_inr=equity_mtm_inr,
                entry_level_price=(
                    float(signal_level_price)
                    if signal_level_price is not None
                    else float(tp["entry_price"])
                ),
                signal_level_source=signal_level_source,
                signal_level_symbol=signal_level_symbol,
                signal_level_time_utc=signal_level_time_utc,
            )
        else:
            opened_payload = {
                "symbol": symbol,
                "position_id": pos.id,
                "trade_instrument_mode": instrument_mode,
                "option": final_symbol,
                "option_tradingsymbol": final_symbol,
                "order_id": res.order_id,
                "dry_run": res.dry_run,
                "transaction": open_txn,
                "side": ev.proposed_side,
                "tier_at_entry": decision.tier,
                "risk_budget_inr": budget,
                "quantity_lots": qty_lots,
                "lot_sizing_reason": lot_sizing_reason,
                "equity_mtm_inr": equity_mtm_inr,
                "drawdown_pct": drawdown_pct,
                "avg_entry_price_inr": float(avg_px) if avg_px is not None else None,
                "quantity_contracts": qty,
                "entry_level_price": (
                    float(signal_level_price)
                    if signal_level_price is not None
                    else float(tp["entry_price"])
                ),
                "signal_level_source": signal_level_source,
                "signal_level_symbol": signal_level_symbol,
                "signal_level_time_utc": signal_level_time_utc,
            }
        self._log_event("TRADE_POSITION_OPENED", opened_payload)

    def _persist_snapshot(self, symbol: str, cycle_time: datetime, decision) -> None:
        row = RegimeSnapshot(
            symbol=symbol,
            snapshot_time=cycle_time,
            tier=decision.tier,
            macro_direction=decision.macro_direction,
            confirmation_passed=decision.confirmation_passed,
            details=decision.details,
        )
        db.session.add(row)
        db.session.commit()
        self._log_event(
            "REGIME_CLASSIFIED",
            {
                "symbol": symbol,
                "tier": decision.tier,
                "macro_direction": decision.macro_direction,
                "confirmation_passed": decision.confirmation_passed,
            },
        )

    def _log_event(self, event_type: str, payload: dict) -> None:
        if not self._should_persist_system_event(event_type):
            self.logger.info("%s %s", event_type, payload)
            return
        event = SystemEvent(event_type=event_type, event_time=datetime.now(timezone.utc), payload=payload)
        db.session.add(event)
        db.session.commit()
        self.logger.info("%s %s", event_type, payload)

    def _finalize_cycle_summary(self, cycle_time: datetime) -> None:
        """Milestone 3 FSM snapshot: daily lock, open-book flag, equity peak drawdown."""
        tz = self.app.config.get("APP_TIMEZONE", "Asia/Kolkata")
        cfg = dict(self.app.config)
        default_eq = float(cfg.get("STARTING_EQUITY_INR", 1_000_000))
        _g = cfg.get("V1_GREEN_DAY_GRADUAL_RESTORE", False)
        green_gradual = _g if isinstance(_g, bool) else str(_g).lower() == "true"
        raw_symbols = cfg.get("SYMBOLS", [])
        if isinstance(raw_symbols, str):
            symbols = normalize_underlying_symbols([part for part in raw_symbols.split(",") if part.strip()])
        else:
            symbols = normalize_underlying_symbols(list(raw_symbols or []))
        if not symbols:
            symbols = [str(cfg.get("TRADING_INSTRUMENT") or "NIFTY").strip().upper()]

        ledgers: list = []
        total_open = 0
        total_exposure = 0.0
        total_realized = 0.0
        total_day_pnl = 0.0
        total_start_equity = 0.0
        total_losses = 0
        total_trades = 0
        total_consecutive_red = 0
        for symbol in symbols:
            ledger, _ = get_or_create_daily_ledger(
                db.session,
                cycle_time,
                tz,
                symbol=symbol,
                default_starting_equity_inr=default_eq,
                green_gradual_restore=green_gradual,
            )
            ledgers.append(ledger)
            total_open += count_open_positions(db.session, symbol=symbol)
            total_exposure += float(ledger.estimated_exposure_inr)
            total_realized += float(ledger.realized_pnl_inr)
            total_day_pnl += float(ledger.realized_pnl_inr)
            total_start_equity += float(ledger.starting_equity_inr or default_eq)
            total_losses += int(getattr(ledger, "loss_trades_today", 0))
            total_trades += int(ledger.trades_opened_count)
            total_consecutive_red = max(total_consecutive_red, int(ledger.consecutive_red_days))

        ledger = ledgers[0]
        metrics = {
            "day_pnl_pct": (total_day_pnl / total_start_equity) if total_start_equity > 0 else 0.0,
            "loss_trades_today": total_losses,
        }
        params_v1 = Version1TradingParams.from_app_config(cfg)
        locked = metrics["day_pnl_pct"] <= -params_v1.daily_loss_cap_pct + 1e-12 or total_losses >= params_v1.max_loss_trades_per_day
        if locked:
            self._cycle_fsm.append("DAILY_LOCK")
            if self._daily_lock_event_date != ledger.session_date:
                self._log_event(
                    "SESSION_DAILY_LOCK_ACTIVE",
                    {
                        "session_date": str(ledger.session_date),
                        "day_pnl_pct": metrics["day_pnl_pct"],
                        "loss_trades_today": metrics["loss_trades_today"],
                    },
                )
                self._daily_lock_event_date = ledger.session_date
        if total_open > 0:
            self._cycle_fsm.append("POSITION_OPEN")
        ceq = total_start_equity + total_realized
        peak, dd = touch_peak_drawdown(db.session, ceq, symbol="__TOTAL__")
        self.last_equity_mtm_inr = ceq
        self.last_peak_equity_inr = peak
        self.last_drawdown_pct = dd
        self.last_cycle_fsm = list(self._cycle_fsm)
        self._log_event(
            "BOT_CYCLE_FSM",
            {
                "states": self._cycle_fsm,
                "cycle_time": cycle_time.isoformat(),
                "drawdown_pct": dd,
                "equity_mtm_inr": ceq,
                "daily_lock": locked,
                "open_positions": total_open,
            },
        )

    def _get_or_create_state(self, symbol: str) -> RegimeState:
        state = RegimeState.query.filter_by(symbol=symbol).first()
        if state:
            return state
        state = RegimeState(symbol=symbol)
        db.session.add(state)
        db.session.commit()
        return state

