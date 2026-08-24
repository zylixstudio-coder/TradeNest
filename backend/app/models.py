from datetime import datetime, timezone
from .extensions import db


class Candle(db.Model):
    __tablename__ = "candles"

    id = db.Column(db.BigInteger, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, index=True)
    timeframe = db.Column(db.String(10), nullable=False, index=True)  # 5m, 1h, 4h
    open_time = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    close_time = db.Column(db.DateTime(timezone=True), nullable=False)
    open = db.Column(db.Float, nullable=False)
    high = db.Column(db.Float, nullable=False)
    low = db.Column(db.Float, nullable=False)
    close = db.Column(db.Float, nullable=False)
    volume = db.Column(db.Float, nullable=False, default=0.0)
    is_closed = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        db.UniqueConstraint("symbol", "timeframe", "open_time", name="uq_candle_symbol_tf_time"),
    )


class RegimeSnapshot(db.Model):
    __tablename__ = "regime_snapshots"

    id = db.Column(db.BigInteger, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, index=True)
    snapshot_time = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    tier = db.Column(db.String(20), nullable=False)  # TIER_1, TIER_2, TIER_3
    macro_direction = db.Column(db.String(10), nullable=False)  # BULLISH/BEARISH/RANGE
    confirmation_passed = db.Column(db.Boolean, nullable=False, default=False)
    details = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class SystemEvent(db.Model):
    __tablename__ = "system_events"

    id = db.Column(db.BigInteger, primary_key=True)
    event_type = db.Column(db.String(40), nullable=False, index=True)
    event_time = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    payload = db.Column(db.JSON, nullable=False, default=dict)


class RegimeState(db.Model):
    __tablename__ = "regime_states"

    id = db.Column(db.BigInteger, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, unique=True, index=True)
    active_tier = db.Column(db.String(20), nullable=False, default="TIER_3")
    active_direction = db.Column(db.String(10), nullable=False, default="RANGE")
    last_4h_open_time = db.Column(db.DateTime(timezone=True), nullable=True)
    last_regime_classification_4h_open_time = db.Column(db.DateTime(timezone=True), nullable=True)
    last_5m_close_time = db.Column(db.DateTime(timezone=True), nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class InstrumentTimeframeSetting(db.Model):
    """Per-symbol timeframe policy controls used by regime + entry logic."""

    __tablename__ = "instrument_timeframe_settings"

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, unique=True, index=True)
    use_4h_macro = db.Column(db.Boolean, nullable=False, default=True)
    use_2h_macro = db.Column(db.Boolean, nullable=False, default=False)
    use_1h_macro = db.Column(db.Boolean, nullable=False, default=False)
    use_1d_macro = db.Column(db.Boolean, nullable=False, default=False)
    use_4h = db.Column(db.Boolean, nullable=False, default=True)
    use_2h = db.Column(db.Boolean, nullable=False, default=False)
    use_1h = db.Column(db.Boolean, nullable=False, default=True)
    use_15m = db.Column(db.Boolean, nullable=False, default=True)
    use_10m = db.Column(db.Boolean, nullable=False, default=False)
    use_1m = db.Column(db.Boolean, nullable=False, default=False)
    trade_enabled = db.Column(db.Boolean, nullable=False, default=True)
    use_fixed_stop_loss = db.Column(db.Boolean, nullable=False, default=False)
    fixed_stop_loss_pct = db.Column(db.Float, nullable=False, default=0.0)
    use_fixed_target_price = db.Column(db.Boolean, nullable=False, default=False)
    fixed_target_price_pct = db.Column(db.Float, nullable=False, default=0.0)
    theta_flat_exit_minutes = db.Column(db.Float, nullable=True)
    theta_flat_exit_max_r = db.Column(db.Float, nullable=True)
    universal_under_half_r_wait_minutes = db.Column(db.Integer, nullable=True)
    universal_under_half_r_min_r = db.Column(db.Float, nullable=True)
    base_atr_timeframe = db.Column(db.String(4), nullable=False, default="5m")
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class BotRuntimeState(db.Model):
    """Per-symbol runtime row: equity peak, drawdown sizing, Version 1 §8 compound bonus lots."""

    __tablename__ = "bot_runtime_state"

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, unique=True, index=True, default="NIFTY")
    peak_equity_inr = db.Column(db.Float, nullable=False, default=0.0)
    v1_compound_extra_lots = db.Column(db.Integer, nullable=False, default=0)
    v1_compound_anchor_equity_inr = db.Column(db.Float, nullable=True)


class KiteCredential(db.Model):
    """Persisted Kite access token (singleton row) — survives restarts and sessions."""

    __tablename__ = "kite_credentials"

    id = db.Column(db.Integer, primary_key=True)
    access_token = db.Column(db.Text, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class DailyTradingLedger(db.Model):
    """One row per symbol per IST calendar session day — Version 1 §7 daily caps & red-day streak."""

    __tablename__ = "daily_trading_ledgers"

    id = db.Column(db.BigInteger, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, default="NIFTY", index=True)
    session_date = db.Column(db.Date, nullable=False, index=True)
    trades_opened_count = db.Column(db.Integer, nullable=False, default=0)
    realized_pnl_inr = db.Column(db.Float, nullable=False, default=0.0)
    starting_equity_inr = db.Column(db.Float, nullable=True)
    consecutive_red_days = db.Column(db.Integer, nullable=False, default=0)
    loss_trades_today = db.Column(db.Integer, nullable=False, default=0)
    estimated_exposure_inr = db.Column(db.Float, nullable=False, default=0.0)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        db.UniqueConstraint("symbol", "session_date", name="uq_daily_ledger_symbol_session_date"),
    )


class Position(db.Model):
    """Open or closed Milestone 2 position (underlying-centric stops/targets; option leg optional)."""

    __tablename__ = "positions"

    id = db.Column(db.BigInteger, primary_key=True)
    symbol = db.Column(db.String(40), nullable=False, index=True)
    side = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(20), nullable=False, index=True)
    tier_at_entry = db.Column(db.String(20), nullable=False)
    entry_time_utc = db.Column(db.DateTime(timezone=True), nullable=False)
    entry_underlying_price = db.Column(db.Float, nullable=False)
    quantity_lots = db.Column(db.Integer, nullable=False)
    initial_stop_price = db.Column(db.Float, nullable=False)
    current_stop_price = db.Column(db.Float, nullable=False)
    target_price = db.Column(db.Float, nullable=False)
    risk_per_unit = db.Column(db.Float, nullable=False)
    option_tradingsymbol = db.Column(db.String(64), nullable=True)
    option_exchange = db.Column(db.String(12), nullable=False, default="NFO")
    kite_order_id = db.Column(db.String(40), nullable=True)
    avg_entry_price_inr = db.Column(db.Float, nullable=True)
    avg_exit_price_inr = db.Column(db.Float, nullable=True)
    trailing_armed = db.Column(db.Boolean, nullable=False, default=False)
    extreme_price_since_entry = db.Column(db.Float, nullable=True)
    entry_tk_bias = db.Column(db.String(8), nullable=True)
    exit_reason = db.Column(db.String(80), nullable=True)
    closed_at_utc = db.Column(db.DateTime(timezone=True), nullable=True)
    realized_pnl_inr = db.Column(db.Float, nullable=True)
    net_day_pnl_inr = db.Column(db.Float, nullable=True)
    r_multiple = db.Column(db.Float, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
