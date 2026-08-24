from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import InternalError, OperationalError, ProgrammingError, SQLAlchemyError

from .extensions import db
from .instrument_policy import normalize_underlying_symbols
from .instrument_profiles import INSTRUMENT_PROFILES, get_instrument_profile
from .models import InstrumentTimeframeSetting
from .timeframe_policy import TimeframePolicy

SUPPORTED_INSTRUMENTS: tuple[str, ...] = tuple(INSTRUMENT_PROFILES.keys())


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def timeframe_defaults_for_symbol(symbol: str) -> dict[str, bool | str | float | int | None]:
    profile = get_instrument_profile(symbol)
    return {
        "use_4h_macro": True,
        "use_2h_macro": False,
        "use_1h_macro": False,
        "use_1d_macro": False,
        "use_4h": True,
        "use_2h": False,
        "use_1h": True,
        "use_15m": True,
        "use_10m": False,
        "use_1m": False,
        "trade_enabled": True,
        "use_fixed_stop_loss": False,
        "fixed_stop_loss_pct": 0.0,
        "use_fixed_target_price": False,
        "fixed_target_price_pct": 0.0,
        "theta_flat_exit_minutes": None,
        "theta_flat_exit_max_r": None,
        "universal_under_half_r_wait_minutes": None,
        "universal_under_half_r_min_r": None,
        "base_atr_timeframe": "5m",
        "symbol": profile.symbol,
    }


def timeframe_policy_from_setting(row: InstrumentTimeframeSetting | None, *, symbol: str) -> TimeframePolicy:
    defaults = timeframe_defaults_for_symbol(symbol)
    use_10m = False
    if row is not None:
        use_10m = str(getattr(row, "base_atr_timeframe", "5m") or "5m").strip().lower() == "10m"
        return TimeframePolicy(
            use_4h_macro=bool(row.use_4h_macro),
            use_2h_macro=bool(row.use_2h_macro),
            use_1h_macro=bool(row.use_1h_macro),
            use_4h=bool(row.use_4h),
            use_2h=bool(row.use_2h),
            use_1h=bool(row.use_1h),
            use_15m=bool(row.use_15m),
            use_10m=bool(row.use_10m),
            use_1m=bool(row.use_1m),
            use_1d_macro=bool(row.use_1d_macro),
            base_atr_timeframe="10m" if use_10m else "5m",
        )
    return TimeframePolicy(
        use_4h_macro=bool(defaults["use_4h_macro"]),
        use_2h_macro=bool(defaults["use_2h_macro"]),
        use_1h_macro=bool(defaults["use_1h_macro"]),
        use_4h=bool(defaults["use_4h"]),
        use_2h=bool(defaults["use_2h"]),
        use_1h=bool(defaults["use_1h"]),
        use_15m=bool(defaults["use_15m"]),
        use_10m=bool(defaults["use_10m"]),
        use_1m=bool(defaults["use_1m"]),
        use_1d_macro=bool(defaults["use_1d_macro"]),
        base_atr_timeframe="5m",
    )


def serialize_timeframe_setting(row: InstrumentTimeframeSetting | None, *, symbol: str) -> dict[str, Any]:
    defaults = timeframe_defaults_for_symbol(symbol)
    if row is None:
        out = dict(defaults)
        out["updated_at"] = None
        return out
    return {
        "symbol": row.symbol,
        "use_4h_macro": bool(row.use_4h_macro),
        "use_2h_macro": bool(row.use_2h_macro),
        "use_1h_macro": bool(row.use_1h_macro),
        "use_1d_macro": bool(row.use_1d_macro),
        "use_4h": bool(row.use_4h),
        "use_2h": bool(row.use_2h),
        "use_1h": bool(row.use_1h),
        "use_15m": bool(row.use_15m),
        "use_10m": bool(row.use_10m),
        "use_1m": bool(row.use_1m),
        "trade_enabled": bool(getattr(row, "trade_enabled", True)),
        "use_fixed_stop_loss": bool(getattr(row, "use_fixed_stop_loss", False)),
        "fixed_stop_loss_pct": float(getattr(row, "fixed_stop_loss_pct", 0.0) or 0.0),
        "use_fixed_target_price": bool(getattr(row, "use_fixed_target_price", False)),
        "fixed_target_price_pct": float(getattr(row, "fixed_target_price_pct", 0.0) or 0.0),
        "theta_flat_exit_minutes": (
            float(row.theta_flat_exit_minutes) if getattr(row, "theta_flat_exit_minutes", None) is not None else None
        ),
        "theta_flat_exit_max_r": (
            float(row.theta_flat_exit_max_r) if getattr(row, "theta_flat_exit_max_r", None) is not None else None
        ),
        "universal_under_half_r_wait_minutes": (
            int(row.universal_under_half_r_wait_minutes)
            if getattr(row, "universal_under_half_r_wait_minutes", None) is not None
            else None
        ),
        "universal_under_half_r_min_r": (
            float(row.universal_under_half_r_min_r)
            if getattr(row, "universal_under_half_r_min_r", None) is not None
            else None
        ),
        "base_atr_timeframe": str(row.base_atr_timeframe or "5m"),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_timeframe_setting(session, symbol: str) -> InstrumentTimeframeSetting | None:
    sym = (symbol or "NIFTY").strip().upper()
    try:
        return session.query(InstrumentTimeframeSetting).filter_by(symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError, InternalError, SQLAlchemyError):
        try:
            session.rollback()
        except Exception:
            pass
        return None


def get_or_create_timeframe_setting(session, symbol: str) -> tuple[InstrumentTimeframeSetting | None, bool]:
    sym = (symbol or "NIFTY").strip().upper()
    try:
        row = session.query(InstrumentTimeframeSetting).filter_by(symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError, InternalError, SQLAlchemyError):
        try:
            session.rollback()
        except Exception:
            pass
        return None, False
    if row is not None:
        return row, False
    defaults = timeframe_defaults_for_symbol(sym)
    row = InstrumentTimeframeSetting(
        symbol=sym,
        use_4h_macro=bool(defaults["use_4h_macro"]),
        use_2h_macro=bool(defaults["use_2h_macro"]),
        use_1h_macro=bool(defaults["use_1h_macro"]),
        use_1d_macro=bool(defaults["use_1d_macro"]),
        use_4h=bool(defaults["use_4h"]),
        use_2h=bool(defaults["use_2h"]),
        use_1h=bool(defaults["use_1h"]),
        use_15m=bool(defaults["use_15m"]),
        use_10m=bool(defaults["use_10m"]),
        use_1m=bool(defaults["use_1m"]),
        trade_enabled=bool(defaults["trade_enabled"]),
        use_fixed_stop_loss=bool(defaults["use_fixed_stop_loss"]),
        fixed_stop_loss_pct=float(defaults["fixed_stop_loss_pct"]),
        use_fixed_target_price=bool(defaults["use_fixed_target_price"]),
        fixed_target_price_pct=float(defaults["fixed_target_price_pct"]),
        theta_flat_exit_minutes=defaults["theta_flat_exit_minutes"],
        theta_flat_exit_max_r=defaults["theta_flat_exit_max_r"],
        universal_under_half_r_wait_minutes=defaults["universal_under_half_r_wait_minutes"],
        universal_under_half_r_min_r=defaults["universal_under_half_r_min_r"],
        base_atr_timeframe=str(defaults["base_atr_timeframe"]),
    )
    session.add(row)
    session.flush()
    return row, True


def update_timeframe_setting(session, symbol: str, **updates: Any) -> tuple[InstrumentTimeframeSetting | None, bool]:
    row, created = get_or_create_timeframe_setting(session, symbol)
    if row is None:
        return None, False
    bool_fields = {
        "use_4h_macro",
        "use_2h_macro",
        "use_1h_macro",
        "use_1d_macro",
        "use_4h",
        "use_2h",
        "use_1h",
        "use_15m",
        "use_10m",
        "use_1m",
        "trade_enabled",
        "use_fixed_stop_loss",
        "use_fixed_target_price",
    }
    for key, value in updates.items():
        if key in bool_fields:
            setattr(row, key, _coerce_bool(value))
        elif key in {"fixed_stop_loss_pct", "fixed_target_price_pct"}:
            pct = float(value or 0.0)
            if pct < 0 or pct > 100:
                raise ValueError(f"{key} must be between 0 and 100")
            setattr(row, key, pct)
        elif key in {"theta_flat_exit_minutes", "theta_flat_exit_max_r", "universal_under_half_r_min_r"}:
            if value is None or value == "":
                setattr(row, key, None)
                continue
            num = float(value)
            if num < 0:
                raise ValueError(f"{key} must be zero or greater")
            setattr(row, key, num)
        elif key == "universal_under_half_r_wait_minutes":
            if value is None or value == "":
                row.universal_under_half_r_wait_minutes = None
                continue
            minutes = int(value)
            if minutes < 0:
                raise ValueError("universal_under_half_r_wait_minutes must be zero or greater")
            row.universal_under_half_r_wait_minutes = minutes
        elif key == "base_atr_timeframe":
            tf = str(value or "5m").strip().lower()
            if tf not in {"5m", "10m"}:
                raise ValueError("base_atr_timeframe must be 5m or 10m")
            row.base_atr_timeframe = tf
    row.updated_at = datetime.now(timezone.utc)
    session.flush()
    return row, created


def ensure_timeframe_settings(session) -> list[InstrumentTimeframeSetting | None]:
    rows: list[InstrumentTimeframeSetting | None] = []
    for symbol in SUPPORTED_INSTRUMENTS:
        row, _created = get_or_create_timeframe_setting(session, symbol)
        rows.append(row)
    session.flush()
    return rows


def enabled_runtime_symbols(session) -> list[str]:
    rows = ensure_timeframe_settings(session)
    out: list[str] = []
    for row in rows:
        if row is not None and bool(getattr(row, "trade_enabled", True)):
            out.append(row.symbol)
    return out


def sync_enabled_symbols_to_config(session, config: dict[str, Any]) -> list[str]:
    rows = ensure_timeframe_settings(session)
    if all(row is None for row in rows):
        raw_symbols = config.get("SYMBOLS", [])
        if isinstance(raw_symbols, str):
            symbols = normalize_underlying_symbols([part for part in raw_symbols.split(",") if part.strip()])
        else:
            symbols = normalize_underlying_symbols(list(raw_symbols or []))
        config["SYMBOLS"] = symbols
        return symbols
    symbols = [row.symbol for row in rows if row is not None and bool(getattr(row, "trade_enabled", True))]
    config["SYMBOLS"] = symbols
    return symbols


def build_symbol_runtime_config(base_cfg: dict[str, Any], symbol: str) -> dict[str, Any]:
    """
    Clone the shared app config and overlay the instrument profile for one symbol.

    This keeps process-wide risk settings intact while making instrument-specific
    routing, lot sizing, and exchange defaults explicit per symbol.
    """
    profile = get_instrument_profile(symbol)
    cfg = dict(base_cfg)
    cfg["TRADING_INSTRUMENT"] = profile.symbol
    cfg["SYMBOLS"] = [profile.symbol]
    cfg["INSTRUMENT_PROFILE"] = profile.as_dict()
    cfg["INSTRUMENT_BROKER_EXCHANGE"] = profile.broker_order_exchange
    setting = get_timeframe_setting(db.session, profile.symbol)
    cfg["INSTRUMENT_TIMEFRAME_SETTINGS"] = serialize_timeframe_setting(setting, symbol=profile.symbol)
    cfg["TIMEFRAME_POLICY"] = timeframe_policy_from_setting(setting, symbol=profile.symbol)
    cfg["TRADE_ENABLED"] = bool(getattr(setting, "trade_enabled", True)) if setting is not None else True
    cfg["V1_FIXED_STOP_LOSS_PCT"] = (
        float(getattr(setting, "fixed_stop_loss_pct", 0.0) or 0.0)
        if setting is not None and bool(getattr(setting, "use_fixed_stop_loss", False))
        else 0.0
    )
    cfg["V1_FIXED_TARGET_PRICE_PCT"] = (
        float(getattr(setting, "fixed_target_price_pct", 0.0) or 0.0)
        if setting is not None and bool(getattr(setting, "use_fixed_target_price", False))
        else 0.0
    )
    if setting is not None:
        exit_overrides = {
            "V1_THETA_FLAT_EXIT_MINUTES": getattr(setting, "theta_flat_exit_minutes", None),
            "V1_THETA_FLAT_EXIT_MAX_R": getattr(setting, "theta_flat_exit_max_r", None),
            "V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES": getattr(
                setting, "universal_under_half_r_wait_minutes", None
            ),
            "V1_UNIVERSAL_UNDER_HALF_R_MIN_R": getattr(setting, "universal_under_half_r_min_r", None),
        }
        for key, value in exit_overrides.items():
            if value is not None:
                cfg[key] = value
    cfg["TRADE_INSTRUMENT_MODE"] = profile.trade_instrument_mode
    cfg["INDEX_LOT_SIZE"] = profile.default_lot_size
    cfg["NIFTY_STRIKE_STEP"] = profile.strike_step
    cfg["V1_ALLOW_OUTSIDE_SESSION"] = profile.default_allow_outside_session
    return cfg
