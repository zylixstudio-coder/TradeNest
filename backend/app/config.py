import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .instrument_policy import filter_kite_instrument_tokens_csv, normalize_underlying_symbols
from .instrument_profiles import get_instrument_profile, resolve_trading_instrument
from .timeframe_policy import resolve_timeframe_policy

# Load backend/.env even when cwd is repo root (e.g. `python backend/run.py`).
_backend_root = Path(__file__).resolve().parent.parent
load_dotenv(_backend_root / ".env")

@dataclass
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/trading_bot",
    )
    app_timezone: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    trading_instrument: str = os.getenv("TRADING_INSTRUMENT", "")
    symbols: str = os.getenv("SYMBOLS", "NIFTY")
    enable_loop: bool = os.getenv("ENABLE_LOOP", "false").lower() == "true"
    data_provider: str = os.getenv("DATA_PROVIDER", "kite")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    log_file_path: str = os.getenv("LOG_FILE_PATH", "")
    log_file_max_bytes: int = int(os.getenv("LOG_FILE_MAX_BYTES", str(10 * 1024 * 1024)))
    log_file_backup_count: int = int(os.getenv("LOG_FILE_BACKUP_COUNT", "5"))
    loop_poll_seconds: int = int(os.getenv("LOOP_POLL_SECONDS", "60"))
    buffer_size: int = int(os.getenv("BUFFER_SIZE", "100"))
    max_trades_per_day: int = int(os.getenv("MAX_TRADES_PER_DAY", "3"))
    kite_api_key: str = os.getenv("KITE_API_KEY", "")
    kite_api_secret: str = os.getenv("KITE_API_SECRET", "")
    kite_redirect_url: str = os.getenv("KITE_REDIRECT_URL", "http://127.0.0.1:8765/")
    kite_oauth_callback_url: str = os.getenv(
        "KITE_OAUTH_CALLBACK_URL",
        "http://127.0.0.1:20267/api/auth/kite/callback",
    )
    app_frontend_url: str = os.getenv("APP_FRONTEND_URL", "http://127.0.0.1:5173/settings")
    kite_access_token: str = os.getenv("KITE_ACCESS_TOKEN", "")
    kite_instrument_tokens: str = os.getenv("KITE_INSTRUMENT_TOKENS", "")
    debug_candle_endpoint: bool = os.getenv("DEBUG_CANDLE_ENDPOINT", "false").lower() == "true"
    enable_trade_eval: bool = (
        os.getenv("ENABLE_TRADE_EVAL", os.getenv("ENABLE_MILESTONE2_EVAL", "false")).lower() == "true"
    )
    kite_order_dry_run: bool = os.getenv("KITE_ORDER_DRY_RUN", "true").lower() == "true"
    kite_market_protection: int = int(os.getenv("KITE_MARKET_PROTECTION", "-1"))
    starting_equity_inr: float = float(os.getenv("STARTING_EQUITY_INR", "1000000"))
    index_lot_size: int = int(os.getenv("INDEX_LOT_SIZE", "75"))
    default_quantity_lots: int = int(os.getenv("DEFAULT_QUANTITY_LOTS", "1"))
    kite_product: str = os.getenv("KITE_PRODUCT", "MIS")
    trade_option_symbol_ce: str = os.getenv(
        "TRADE_OPTION_SYMBOL_CE", os.getenv("MILESTONE2_OPTION_SYMBOL_CE", "")
    )
    trade_option_symbol_pe: str = os.getenv(
        "TRADE_OPTION_SYMBOL_PE", os.getenv("MILESTONE2_OPTION_SYMBOL_PE", "")
    )
    trade_instrument_mode: str = os.getenv("TRADE_INSTRUMENT_MODE", "options")
    trade_future_symbol: str = os.getenv("TRADE_FUTURE_SYMBOL", "")
    trade_strike_mode: str = os.getenv("TRADE_STRIKE_MODE", os.getenv("MILESTONE2_STRIKE_MODE", "auto"))
    nifty_strike_step: int = int(os.getenv("NIFTY_STRIKE_STEP", "50"))
    broker_freeze_after_failures: int = int(os.getenv("BROKER_FREEZE_AFTER_FAILURES", "3"))
    kite_http_timeout_seconds: float = float(os.getenv("KITE_HTTP_TIMEOUT", "15"))
    kite_instruments_cache_seconds: int = int(os.getenv("KITE_INSTRUMENTS_CACHE_SECONDS", str(6 * 3600)))
    v1_greeks_skip_if_missing: bool = os.getenv("V1_GREEKS_SKIP_IF_MISSING", "false").lower() == "true"
    v1_greeks_gamma_max: str = os.getenv("V1_GREEKS_GAMMA_MAX", "")
    v1_atr_mean_window: int = int(os.getenv("V1_ATR_MEAN_WINDOW", "13"))
    v1_max_loss_trades_per_day: int = int(os.getenv("V1_MAX_LOSS_TRADES_PER_DAY", "2"))
    # Optional fixed stop-loss percent by entry price (example: 1.5 means 1.5%).
    v1_fixed_stop_loss_pct: float = float(os.getenv("V1_FIXED_STOP_LOSS_PCT", "0"))
    # Optional fixed target percent by entry price (example: 5 means 5%).
    v1_fixed_target_price_pct: float = float(os.getenv("V1_FIXED_TARGET_PRICE_PCT", "0"))
    # Initial target as an R multiple of the risk to the stop.
    v1_target_r_multiple: float = float(os.getenv("V1_TARGET_R_MULTIPLE", "2.0"))
    # Milestones.txt — drawdown lot scaling from peak equity (fractions 0–1).
    v1_drawdown_reduce_lot_pct: float = float(os.getenv("V1_DRAWDOWN_REDUCE_LOT_PCT", "0.15"))
    v1_drawdown_reset_lot_pct: float = float(os.getenv("V1_DRAWDOWN_RESET_LOT_PCT", "0.25"))
    # Version 1 §7 — size lots from equity × effective_risk_fraction ÷ per-lot risk budget
    v1_use_risk_sized_lots: bool = os.getenv("V1_USE_RISK_SIZED_LOTS", "true").lower() == "true"
    v1_max_risk_lots_cap: int = int(os.getenv("V1_MAX_RISK_LOTS_CAP", "10"))
    # §8 upward compounding (off by default); §13 week-1 disables extra lots
    v1_week1_mode: bool = os.getenv("V1_WEEK1_MODE", "true").lower() == "true"
    v1_upward_compounding_enabled: bool = os.getenv("V1_UPWARD_COMPOUNDING_ENABLED", "false").lower() == "true"
    v1_compound_equity_growth_frac: float = float(os.getenv("V1_COMPOUND_EQUITY_GROWTH_FRAC", "0.05"))
    v1_max_compound_extra_lots: int = int(os.getenv("V1_MAX_COMPOUND_EXTRA_LOTS", "5"))
    v1_compound_min_closed_trades: int = int(os.getenv("V1_COMPOUND_MIN_CLOSED_TRADES", "20"))
    # Win/loss ladder lots: base on first trade; +1 per win / −1 per loss up to max (independent of §7 risk sizing).
    v1_streak_lot_sizing_enabled: bool = os.getenv("V1_STREAK_LOT_SIZING_ENABLED", "false").lower() == "true"
    v1_streak_base_lots: int = int(os.getenv("V1_STREAK_BASE_LOTS", os.getenv("DEFAULT_QUANTITY_LOTS", "1")))
    v1_streak_max_lots: int = int(os.getenv("V1_STREAK_MAX_LOTS", "5"))
    v1_use_4h_macro: bool = os.getenv("V1_USE_4H_MACRO", "true").lower() == "true"
    v1_use_2h_macro: bool = os.getenv("V1_USE_2H_MACRO", "false").lower() == "true"
    v1_use_1h_macro: bool = os.getenv("V1_USE_1H_MACRO", "false").lower() == "true"
    v1_use_1d_macro: bool = os.getenv("V1_USE_1D_MACRO", "false").lower() == "true"
    v1_use_4h: bool = os.getenv("V1_USE_4H", "true").lower() == "true"
    v1_use_2h: bool = os.getenv("V1_USE_2H", "false").lower() == "true"
    v1_use_10m: bool = os.getenv("V1_USE_10M", "false").lower() == "true"
    v1_require_vwap_entry: bool = os.getenv("V1_REQUIRE_VWAP_ENTRY", "false").lower() == "true"
    v1_vwap_window: int = int(os.getenv("V1_VWAP_WINDOW", "0"))
    # Trade audit: only entry_time_utc, tier_at_entry, risk_budget_inr, r_multiple, equity_mtm_inr in DB
    trade_audit_minimal_payload: bool = os.getenv("TRADE_AUDIT_MINIMAL_PAYLOAD", "true").lower() == "true"
    # When false, routine cycle events are not written to system_events (still logged to app logger).
    log_operational_system_events: bool = os.getenv("LOG_OPERATIONAL_SYSTEM_EVENTS", "true").lower() == "true"
    # §14.1 — literal §3: only re-run full regime classify when the latest closed 4H bar changes.
    v1_strict_4h_regime_step: bool = os.getenv("V1_STRICT_4H_REGIME_STEP", "false").lower() == "true"
    # Dev/sandbox: skip regular session entry gate (time_risk uses 1.0 outside bands).
    v1_allow_outside_session: bool = os.getenv("V1_ALLOW_OUTSIDE_SESSION", "false").lower() == "true"
    # §14.2 — green day reduces consecutive_red_days by 1 instead of session reset to 0.
    v1_green_day_gradual_restore: bool = os.getenv("V1_GREEN_DAY_GRADUAL_RESTORE", "false").lower() == "true"
    # §14.3 — enforce IDLE↔REGIME_UPDATE bookends (Milestone3CycleFsm); tags still drive BOT_CYCLE_FSM.
    milestone3_fsm_strict: bool = os.getenv("MILESTONE3_FSM_STRICT", "false").lower() == "true"
    # §14.4 — refuse live opens unless KITE_PRODUCT is MIS (intraday / no overnight carry).
    reject_non_mis_product: bool = os.getenv("REJECT_NON_MIS_PRODUCT", "false").lower() == "true"
    # §14.6 — optional gate: live opens require replay script to have written the marker file.
    enforce_replay_gate: bool = os.getenv("ENFORCE_REPLAY_GATE", "false").lower() == "true"
    replay_gate_marker_path: str = os.getenv("REPLAY_GATE_MARKER_PATH", "")
    # §14.7 — second sync pass when data quality reports gaps/lateness (lightweight, not full feed recovery).
    data_sync_retry_on_gap: bool = os.getenv("DATA_SYNC_RETRY_ON_GAP", "true").lower() == "true"
    # Broker execution: kite (Zerodha), dhan (DhanHQ), or upstox (sandbox/live)
    broker_execution_provider: str = os.getenv("BROKER_EXECUTION_PROVIDER", "kite")
    dhan_client_id: str = os.getenv("DHAN_CLIENT_ID", "")
    dhan_access_token: str = os.getenv("DHAN_ACCESS_TOKEN", "")
    dhan_api_base_url: str = os.getenv("DHAN_API_BASE_URL", "https://sandbox.dhan.co/v2")
    dhan_order_dry_run: bool = os.getenv("DHAN_ORDER_DRY_RUN", "true").lower() == "true"
    dhan_product: str = os.getenv("DHAN_PRODUCT", "INTRADAY")
    dhan_instruments_csv_url: str = os.getenv(
        "DHAN_INSTRUMENTS_CSV_URL",
        "https://images.dhan.co/api-data/api-scrip-master-detailed.csv",
    )
    dhan_instruments_cache_path: str = os.getenv("DHAN_INSTRUMENTS_CACHE_PATH", "")
    dhan_instruments_cache_seconds: int = int(os.getenv("DHAN_INSTRUMENTS_CACHE_SECONDS", str(6 * 3600)))
    dhan_http_timeout_seconds: float = float(os.getenv("DHAN_HTTP_TIMEOUT", "15"))
    dhan_order_status_wait_seconds: float = float(os.getenv("DHAN_ORDER_STATUS_WAIT_SECONDS", "8"))
    dhan_order_status_poll_seconds: float = float(os.getenv("DHAN_ORDER_STATUS_POLL_SECONDS", "1"))
    dhan_postback_secret: str = os.getenv("DHAN_POSTBACK_SECRET", "")
    upstox_api_key: str = os.getenv("UPSTOX_API_KEY", "")
    upstox_api_secret: str = os.getenv("UPSTOX_API_SECRET", "")
    upstox_access_token: str = os.getenv("UPSTOX_ACCESS_TOKEN", "")
    upstox_base_url: str = os.getenv("UPSTOX_BASE_URL", "https://api.upstox.com/v2")
    upstox_hft_base_url: str = os.getenv("UPSTOX_HFT_BASE_URL", "https://api-hft.upstox.com/v3")
    upstox_order_dry_run: bool = os.getenv("UPSTOX_ORDER_DRY_RUN", "true").lower() == "true"
    upstox_product: str = os.getenv("UPSTOX_PRODUCT", "D")
    upstox_validity: str = os.getenv("UPSTOX_VALIDITY", "DAY")
    upstox_slice_orders: bool = os.getenv("UPSTOX_SLICE_ORDERS", "false").lower() == "true"
    upstox_market_protection: int = int(os.getenv("UPSTOX_MARKET_PROTECTION", "-1"))
    upstox_algo_name: str = os.getenv("UPSTOX_ALGO_NAME", "")
    upstox_instruments_json_url: str = os.getenv(
        "UPSTOX_INSTRUMENTS_JSON_URL",
        "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz",
    )
    upstox_instruments_cache_path: str = os.getenv("UPSTOX_INSTRUMENTS_CACHE_PATH", "")
    upstox_instruments_cache_seconds: int = int(os.getenv("UPSTOX_INSTRUMENTS_CACHE_SECONDS", str(6 * 3600)))
    upstox_http_timeout_seconds: float = float(os.getenv("UPSTOX_HTTP_TIMEOUT", "15"))
    # Strategy upgrades (files/strategy-by-claude)
    sandbox_mode: bool = os.getenv("SANDBOX_MODE", "false").lower() == "true"
    sandbox_allow_tier3: bool = os.getenv("SANDBOX_ALLOW_TIER3", "true").lower() == "true"
    sandbox_skip_atr_expansion: bool = os.getenv("SANDBOX_SKIP_ATR_EXPANSION", "true").lower() == "true"
    sandbox_skip_range_block: bool = os.getenv("SANDBOX_SKIP_RANGE_BLOCK", "false").lower() == "true"
    sandbox_atr_period: int = int(os.getenv("SANDBOX_ATR_PERIOD", "10"))
    sandbox_atr_mean_window: int = int(os.getenv("SANDBOX_ATR_MEAN_WINDOW", "8"))
    v1_market_day_classifier_enabled: bool = (
        os.getenv("V1_MARKET_DAY_CLASSIFIER_ENABLED", "true").lower() == "true"
    )
    v1_range_day_ratio_threshold: float = float(os.getenv("V1_RANGE_DAY_RATIO_THRESHOLD", "0.5"))
    v1_event_risk_dates: str = os.getenv("V1_EVENT_RISK_DATES", "")
    v1_mean_reversion_enabled: bool = os.getenv("V1_MEAN_REVERSION_ENABLED", "true").lower() == "true"
    v1_mean_reversion_bb_period: int = int(os.getenv("V1_MEAN_REVERSION_BB_PERIOD", "20"))
    v1_mean_reversion_bb_std: float = float(os.getenv("V1_MEAN_REVERSION_BB_STD", "2.0"))
    v1_mean_reversion_rsi_period: int = int(os.getenv("V1_MEAN_REVERSION_RSI_PERIOD", "14"))
    v1_mean_reversion_rsi_oversold: float = float(os.getenv("V1_MEAN_REVERSION_RSI_OVERSOLD", "30"))
    v1_mean_reversion_rsi_overbought: float = float(os.getenv("V1_MEAN_REVERSION_RSI_OVERBOUGHT", "70"))
    v1_structure_exit_confirm_bars: int = int(os.getenv("V1_STRUCTURE_EXIT_CONFIRM_BARS", "2"))
    v1_structure_exit_atr_buffer: float = float(os.getenv("V1_STRUCTURE_EXIT_ATR_BUFFER", "0.2"))
    v1_min_bars_before_structure_exit: int = int(os.getenv("V1_MIN_BARS_BEFORE_STRUCTURE_EXIT", "1"))
    v1_tenkan_exit_only_when_losing: bool = os.getenv("V1_TENKAN_EXIT_ONLY_WHEN_LOSING", "false").lower() == "true"
    v1_theta_flat_exit_minutes: float = float(os.getenv("V1_THETA_FLAT_EXIT_MINUTES", "20"))
    v1_theta_flat_exit_max_r: float = float(os.getenv("V1_THETA_FLAT_EXIT_MAX_R", "0.3"))
    v1_theta_flat_only_when_losing: bool = os.getenv("V1_THETA_FLAT_ONLY_WHEN_LOSING", "false").lower() == "true"
    v1_universal_under_half_r_wait_minutes: int = int(
        os.getenv("V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES", "120")
    )
    v1_universal_under_half_r_min_r: float = float(
        os.getenv("V1_UNIVERSAL_UNDER_HALF_R_MIN_R", "0.5")
    )
    v1_late_session_cutoff_hour: int = int(os.getenv("V1_LATE_SESSION_CUTOFF_HOUR", "14"))
    v1_late_session_cutoff_minute: int = int(os.getenv("V1_LATE_SESSION_CUTOFF_MINUTE", "30"))
    v1_weak_trend_risk_mult: float = float(os.getenv("V1_WEAK_TREND_RISK_MULT", "0.5"))
    v1_tier12_overrides_range_day: bool = (
        os.getenv("V1_TIER12_OVERRIDES_RANGE_DAY", "true").lower() == "true"
    )
    v1_require_15m_alignment: bool = os.getenv("V1_REQUIRE_15M_ALIGNMENT", "true").lower() == "true"

    def as_dict(self) -> dict:
        trading_instrument_raw = os.getenv("TRADING_INSTRUMENT", "")
        symbols_csv = os.getenv("SYMBOLS", "NIFTY")
        kite_tokens_raw = os.getenv("KITE_INSTRUMENT_TOKENS", "")
        active_instrument = resolve_trading_instrument(
            trading_instrument=trading_instrument_raw,
            symbols_csv=symbols_csv,
        )
        profile = get_instrument_profile(active_instrument)
        if "SYMBOLS" in os.environ:
            requested_symbols = normalize_underlying_symbols([x for x in symbols_csv.split(",") if x.strip()])
            symbols = requested_symbols if requested_symbols else [profile.symbol]
        else:
            symbols = [profile.symbol]

        explicit_instrument = bool(trading_instrument_raw.strip())
        multi_symbol_mode = len(symbols) > 1
        trade_instrument_mode = self.trade_instrument_mode
        index_lot_size = self.index_lot_size
        nifty_strike_step = self.nifty_strike_step
        kite_tokens = filter_kite_instrument_tokens_csv(kite_tokens_raw)
        allow_outside_session = self.v1_allow_outside_session

        if explicit_instrument:
            trade_instrument_mode = profile.trade_instrument_mode
            index_lot_size = profile.default_lot_size
            nifty_strike_step = profile.strike_step
            if not multi_symbol_mode and profile.kite_instrument_token:
                kite_tokens = f"{profile.symbol}:{profile.kite_instrument_token}"
            if "V1_ALLOW_OUTSIDE_SESSION" not in os.environ:
                allow_outside_session = profile.default_allow_outside_session
        else:
            if "TRADE_INSTRUMENT_MODE" not in os.environ:
                trade_instrument_mode = profile.trade_instrument_mode
            if "INDEX_LOT_SIZE" not in os.environ:
                index_lot_size = profile.default_lot_size
            if "NIFTY_STRIKE_STEP" not in os.environ and profile.strike_step:
                nifty_strike_step = profile.strike_step
            if not kite_tokens and profile.kite_instrument_token:
                kite_tokens = f"{profile.symbol}:{profile.kite_instrument_token}"
            if "V1_ALLOW_OUTSIDE_SESSION" not in os.environ:
                allow_outside_session = profile.default_allow_outside_session

        base_cfg = {
            "TRADING_INSTRUMENT": active_instrument,
            "SYMBOLS": symbols,
        }
        tf_policy = resolve_timeframe_policy(base_cfg)

        return {
            "SQLALCHEMY_DATABASE_URI": self.database_url,
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "APP_TIMEZONE": self.app_timezone,
            "TRADING_INSTRUMENT": active_instrument,
            "INSTRUMENT_PROFILE": profile.as_dict(),
            "INSTRUMENT_BROKER_EXCHANGE": profile.broker_order_exchange,
            "SYMBOLS": symbols,
            "ENABLE_LOOP": os.getenv("ENABLE_LOOP", "false").lower() == "true",
            "DATA_PROVIDER": self.data_provider,
            "LOG_LEVEL": self.log_level,
            "LOG_FILE_PATH": self.log_file_path or None,
            "LOG_FILE_MAX_BYTES": self.log_file_max_bytes,
            "LOG_FILE_BACKUP_COUNT": self.log_file_backup_count,
            "LOOP_POLL_SECONDS": self.loop_poll_seconds,
            "BUFFER_SIZE": self.buffer_size,
            "MAX_TRADES_PER_DAY": self.max_trades_per_day,
            "KITE_API_KEY": self.kite_api_key,
            "KITE_API_SECRET": self.kite_api_secret,
            "KITE_REDIRECT_URL": self.kite_redirect_url,
            "KITE_OAUTH_CALLBACK_URL": self.kite_oauth_callback_url,
            "APP_FRONTEND_URL": self.app_frontend_url,
            "KITE_ACCESS_TOKEN": self.kite_access_token,
            "KITE_INSTRUMENT_TOKENS": kite_tokens,
            "DEBUG_CANDLE_ENDPOINT": os.getenv("DEBUG_CANDLE_ENDPOINT", "false").lower() == "true",
            "ENABLE_TRADE_EVAL": self.enable_trade_eval,
            "ENABLE_MILESTONE2_EVAL": self.enable_trade_eval,
            "KITE_ORDER_DRY_RUN": self.kite_order_dry_run,
            "KITE_MARKET_PROTECTION": self.kite_market_protection,
            "STARTING_EQUITY_INR": self.starting_equity_inr,
            "INDEX_LOT_SIZE": index_lot_size,
            "DEFAULT_QUANTITY_LOTS": self.default_quantity_lots,
            "KITE_PRODUCT": self.kite_product,
            "TRADE_OPTION_SYMBOL_CE": self.trade_option_symbol_ce,
            "TRADE_OPTION_SYMBOL_PE": self.trade_option_symbol_pe,
            "TRADE_INSTRUMENT_MODE": trade_instrument_mode,
            "TRADE_FUTURE_SYMBOL": self.trade_future_symbol,
            "TRADE_STRIKE_MODE": self.trade_strike_mode,
            "MILESTONE2_OPTION_SYMBOL_CE": self.trade_option_symbol_ce,
            "MILESTONE2_OPTION_SYMBOL_PE": self.trade_option_symbol_pe,
            "MILESTONE2_STRIKE_MODE": self.trade_strike_mode,
            "NIFTY_STRIKE_STEP": nifty_strike_step,
            "BROKER_FREEZE_AFTER_FAILURES": self.broker_freeze_after_failures,
            "KITE_HTTP_TIMEOUT": self.kite_http_timeout_seconds,
            "KITE_INSTRUMENTS_CACHE_SECONDS": self.kite_instruments_cache_seconds,
            "V1_GREEKS_SKIP_IF_MISSING": self.v1_greeks_skip_if_missing,
            "V1_GREEKS_GAMMA_MAX": self.v1_greeks_gamma_max or None,
            "V1_ATR_MEAN_WINDOW": self.v1_atr_mean_window,
            "V1_MAX_LOSS_TRADES_PER_DAY": self.v1_max_loss_trades_per_day,
            "V1_FIXED_STOP_LOSS_PCT": self.v1_fixed_stop_loss_pct,
            "V1_FIXED_TARGET_PRICE_PCT": self.v1_fixed_target_price_pct,
            "V1_TARGET_R_MULTIPLE": self.v1_target_r_multiple,
            "V1_REQUIRE_VWAP_ENTRY": self.v1_require_vwap_entry,
            "V1_VWAP_WINDOW": self.v1_vwap_window,
            "V1_DRAWDOWN_REDUCE_LOT_PCT": self.v1_drawdown_reduce_lot_pct,
            "V1_DRAWDOWN_RESET_LOT_PCT": self.v1_drawdown_reset_lot_pct,
            "V1_USE_RISK_SIZED_LOTS": self.v1_use_risk_sized_lots,
            "V1_MAX_RISK_LOTS_CAP": self.v1_max_risk_lots_cap,
            "V1_MAX_EXPOSURE_PCT": float(os.getenv("V1_MAX_EXPOSURE_PCT", "0.03")),
            "V1_WEEK1_MODE": self.v1_week1_mode,
            "V1_UPWARD_COMPOUNDING_ENABLED": self.v1_upward_compounding_enabled,
            "V1_COMPOUND_EQUITY_GROWTH_FRAC": self.v1_compound_equity_growth_frac,
            "V1_MAX_COMPOUND_EXTRA_LOTS": self.v1_max_compound_extra_lots,
            "V1_COMPOUND_MIN_CLOSED_TRADES": self.v1_compound_min_closed_trades,
            "V1_STREAK_LOT_SIZING_ENABLED": self.v1_streak_lot_sizing_enabled,
            "V1_STREAK_BASE_LOTS": self.v1_streak_base_lots,
            "V1_STREAK_MAX_LOTS": self.v1_streak_max_lots,
            "V1_USE_4H_MACRO": tf_policy.use_4h_macro,
            "V1_USE_2H_MACRO": tf_policy.use_2h_macro,
            "V1_USE_1H_MACRO": tf_policy.use_1h_macro,
            "V1_USE_1D_MACRO": tf_policy.use_1d_macro,
            "V1_USE_4H": tf_policy.use_4h,
            "V1_USE_2H": self.v1_use_2h,
            "V1_USE_10M": self.v1_use_10m,
            "TRADE_AUDIT_MINIMAL_PAYLOAD": self.trade_audit_minimal_payload,
            "LOG_OPERATIONAL_SYSTEM_EVENTS": self.log_operational_system_events,
            "V1_STRICT_4H_REGIME_STEP": self.v1_strict_4h_regime_step,
            "V1_ALLOW_OUTSIDE_SESSION": allow_outside_session,
            "V1_GREEN_DAY_GRADUAL_RESTORE": self.v1_green_day_gradual_restore,
            "MILESTONE3_FSM_STRICT": self.milestone3_fsm_strict,
            "REJECT_NON_MIS_PRODUCT": self.reject_non_mis_product,
            "ENFORCE_REPLAY_GATE": self.enforce_replay_gate,
            "REPLAY_GATE_MARKER_PATH": self.replay_gate_marker_path or None,
            "DATA_SYNC_RETRY_ON_GAP": self.data_sync_retry_on_gap,
            "BROKER_EXECUTION_PROVIDER": self.broker_execution_provider,
            "DHAN_CLIENT_ID": self.dhan_client_id,
            "DHAN_ACCESS_TOKEN": self.dhan_access_token,
            "DHAN_API_BASE_URL": self.dhan_api_base_url,
            "DHAN_ORDER_DRY_RUN": self.dhan_order_dry_run,
            "DHAN_PRODUCT": self.dhan_product,
            "DHAN_INSTRUMENTS_CSV_URL": self.dhan_instruments_csv_url,
            "DHAN_INSTRUMENTS_CACHE_PATH": self.dhan_instruments_cache_path or None,
            "DHAN_INSTRUMENTS_CACHE_SECONDS": self.dhan_instruments_cache_seconds,
            "DHAN_HTTP_TIMEOUT": self.dhan_http_timeout_seconds,
            "DHAN_ORDER_STATUS_WAIT_SECONDS": self.dhan_order_status_wait_seconds,
            "DHAN_ORDER_STATUS_POLL_SECONDS": self.dhan_order_status_poll_seconds,
            "DHAN_POSTBACK_SECRET": self.dhan_postback_secret,
            "UPSTOX_API_KEY": self.upstox_api_key,
            "UPSTOX_API_SECRET": self.upstox_api_secret,
            "UPSTOX_ACCESS_TOKEN": self.upstox_access_token,
            "UPSTOX_BASE_URL": self.upstox_base_url,
            "UPSTOX_HFT_BASE_URL": self.upstox_hft_base_url,
            "UPSTOX_ORDER_DRY_RUN": self.upstox_order_dry_run,
            "UPSTOX_PRODUCT": self.upstox_product,
            "UPSTOX_VALIDITY": self.upstox_validity,
            "UPSTOX_SLICE_ORDERS": self.upstox_slice_orders,
            "UPSTOX_MARKET_PROTECTION": self.upstox_market_protection,
            "UPSTOX_ALGO_NAME": self.upstox_algo_name,
            "UPSTOX_INSTRUMENTS_JSON_URL": self.upstox_instruments_json_url,
            "UPSTOX_INSTRUMENTS_CACHE_PATH": self.upstox_instruments_cache_path or None,
            "UPSTOX_INSTRUMENTS_CACHE_SECONDS": self.upstox_instruments_cache_seconds,
            "UPSTOX_HTTP_TIMEOUT": self.upstox_http_timeout_seconds,
            "SANDBOX_MODE": self.sandbox_mode,
            "SANDBOX_ALLOW_TIER3": self.sandbox_allow_tier3,
            "SANDBOX_SKIP_ATR_EXPANSION": self.sandbox_skip_atr_expansion,
            "SANDBOX_SKIP_RANGE_BLOCK": self.sandbox_skip_range_block,
            "V1_REQUIRE_BOS_ENTRY": os.getenv("V1_REQUIRE_BOS_ENTRY", "true").lower() == "true",
            "V1_REQUIRE_CHOCH_ENTRY": os.getenv("V1_REQUIRE_CHOCH_ENTRY", "false").lower() == "true",
            "V1_CHOCH_REVERSAL_MODE": os.getenv("V1_CHOCH_REVERSAL_MODE", "false").lower() == "true",
            "V1_CHOCH_SWING_LOOKBACK": int(os.getenv("V1_CHOCH_SWING_LOOKBACK", "6")),
            "V1_CHOCH_REVERSAL_LOOKBACK": int(os.getenv("V1_CHOCH_REVERSAL_LOOKBACK", "12")),
            "V1_CHOCH_DISTANCE_ATR": float(os.getenv("V1_CHOCH_DISTANCE_ATR", "0.1")),
            "SANDBOX_ATR_PERIOD": self.sandbox_atr_period,
            "SANDBOX_ATR_MEAN_WINDOW": self.sandbox_atr_mean_window,
            "V1_MARKET_DAY_CLASSIFIER_ENABLED": self.v1_market_day_classifier_enabled,
            "V1_RANGE_DAY_RATIO_THRESHOLD": self.v1_range_day_ratio_threshold,
            "V1_EVENT_RISK_DATES": self.v1_event_risk_dates,
            "V1_MEAN_REVERSION_ENABLED": self.v1_mean_reversion_enabled,
            "V1_MEAN_REVERSION_BB_PERIOD": self.v1_mean_reversion_bb_period,
            "V1_MEAN_REVERSION_BB_STD": self.v1_mean_reversion_bb_std,
            "V1_MEAN_REVERSION_RSI_PERIOD": self.v1_mean_reversion_rsi_period,
            "V1_MEAN_REVERSION_RSI_OVERSOLD": self.v1_mean_reversion_rsi_oversold,
            "V1_MEAN_REVERSION_RSI_OVERBOUGHT": self.v1_mean_reversion_rsi_overbought,
            "V1_STRUCTURE_EXIT_CONFIRM_BARS": self.v1_structure_exit_confirm_bars,
            "V1_STRUCTURE_EXIT_ATR_BUFFER": self.v1_structure_exit_atr_buffer,
            "V1_MIN_BARS_BEFORE_STRUCTURE_EXIT": self.v1_min_bars_before_structure_exit,
            "V1_TENKAN_EXIT_ONLY_WHEN_LOSING": self.v1_tenkan_exit_only_when_losing,
            "V1_THETA_FLAT_EXIT_MINUTES": self.v1_theta_flat_exit_minutes,
            "V1_THETA_FLAT_EXIT_MAX_R": self.v1_theta_flat_exit_max_r,
            "V1_THETA_FLAT_ONLY_WHEN_LOSING": self.v1_theta_flat_only_when_losing,
            "V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES": self.v1_universal_under_half_r_wait_minutes,
            "V1_UNIVERSAL_UNDER_HALF_R_MIN_R": self.v1_universal_under_half_r_min_r,
            "V1_LATE_SESSION_CUTOFF_HOUR": self.v1_late_session_cutoff_hour,
            "V1_LATE_SESSION_CUTOFF_MINUTE": self.v1_late_session_cutoff_minute,
            "V1_WEAK_TREND_RISK_MULT": self.v1_weak_trend_risk_mult,
            "V1_TIER12_OVERRIDES_RANGE_DAY": self.v1_tier12_overrides_range_day,
            "V1_REQUIRE_15M_ALIGNMENT": self.v1_require_15m_alignment,
            "TIMEFRAME_POLICY": tf_policy,
            "V1_USE_1H": tf_policy.use_1h,
            "V1_USE_15M": tf_policy.use_15m,
            "V1_USE_1D_MACRO": tf_policy.use_1d_macro,
            "V1_USE_10M": tf_policy.use_10m,
            "V1_USE_1M": tf_policy.use_1m,
        }
