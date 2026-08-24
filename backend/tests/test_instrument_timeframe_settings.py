from pathlib import Path

from flask import Flask

from app.extensions import db
from app.instrument_runtime import (
    build_symbol_runtime_config,
    get_or_create_timeframe_setting,
    serialize_timeframe_setting,
    timeframe_policy_from_setting,
    update_timeframe_setting,
)
from app.services.order_execution.trade_plan import build_trade_plan
from app.services.order_execution.version1_spec import Version1TradingParams


def _make_app(tmp_path: Path) -> Flask:
    app = Flask(__name__)
    db_path = (tmp_path / "instrument_timeframe_settings.db").as_posix()
    app.config.update(
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(app)
    with app.app_context():
        db.create_all()
    return app


def test_default_timeframe_setting_is_created_for_symbol(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        row, created = get_or_create_timeframe_setting(db.session, "GOLD MINI")
        assert created is True
        assert row is not None
        assert row.symbol == "GOLD MINI"
        assert row.base_atr_timeframe == "5m"

        serialized = serialize_timeframe_setting(row, symbol="GOLD MINI")
        assert serialized["symbol"] == "GOLD MINI"
        assert serialized["base_atr_timeframe"] == "5m"
        assert serialized["theta_flat_exit_minutes"] is None
        assert serialized["theta_flat_exit_max_r"] is None
        assert serialized["universal_under_half_r_wait_minutes"] is None
        assert serialized["universal_under_half_r_min_r"] is None

        policy = timeframe_policy_from_setting(row, symbol="GOLD MINI")
        assert policy.base_atr_timeframe == "5m"
        assert policy.use_10m is False


def test_timeframe_setting_update_round_trip(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        row, created = update_timeframe_setting(
            db.session,
            "NIFTY",
            use_2h_macro=True,
            use_1h_macro=False,
            use_10m=True,
            base_atr_timeframe="10m",
        )
        db.session.commit()

        assert created is True
        assert row is not None
        assert row.use_2h_macro is True
        assert row.base_atr_timeframe == "10m"

        policy = timeframe_policy_from_setting(row, symbol="NIFTY")
        assert policy.use_2h_macro is True
        assert policy.use_10m is True
        assert policy.base_atr_timeframe == "10m"
        assert "10m" in policy.regime_timeframes()


def test_symbol_runtime_config_uses_per_symbol_fixed_risk_settings(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        update_timeframe_setting(
            db.session,
            "GOLD MINI",
            use_fixed_stop_loss=True,
            fixed_stop_loss_pct=1.75,
            use_fixed_target_price=True,
            fixed_target_price_pct=4.5,
        )
        db.session.commit()

        cfg = build_symbol_runtime_config({}, "GOLD MINI")
        assert cfg["TRADING_INSTRUMENT"] == "GOLD MINI"
        assert cfg["SYMBOLS"] == ["GOLD MINI"]
        assert cfg["V1_FIXED_STOP_LOSS_PCT"] == 1.75
        assert cfg["V1_FIXED_TARGET_PRICE_PCT"] == 4.5


def test_symbol_runtime_config_keeps_global_exit_settings_without_override(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        update_timeframe_setting(db.session, "NIFTY", use_2h_macro=True)
        db.session.commit()

        cfg = build_symbol_runtime_config(
            {
                "V1_THETA_FLAT_EXIT_MINUTES": 180,
                "V1_THETA_FLAT_EXIT_MAX_R": 0.15,
                "V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES": 120,
                "V1_UNIVERSAL_UNDER_HALF_R_MIN_R": 0.5,
            },
            "NIFTY",
        )

        assert cfg["V1_THETA_FLAT_EXIT_MINUTES"] == 180
        assert cfg["V1_THETA_FLAT_EXIT_MAX_R"] == 0.15
        assert cfg["V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES"] == 120
        assert cfg["V1_UNIVERSAL_UNDER_HALF_R_MIN_R"] == 0.5


def test_symbol_runtime_config_uses_per_symbol_exit_settings(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        row, _created = update_timeframe_setting(
            db.session,
            "GOLD MINI",
            theta_flat_exit_minutes=240,
            theta_flat_exit_max_r=0.2,
            universal_under_half_r_wait_minutes=90,
            universal_under_half_r_min_r=0.35,
        )
        db.session.commit()

        serialized = serialize_timeframe_setting(row, symbol="GOLD MINI")
        assert serialized["theta_flat_exit_minutes"] == 240
        assert serialized["theta_flat_exit_max_r"] == 0.2
        assert serialized["universal_under_half_r_wait_minutes"] == 90
        assert serialized["universal_under_half_r_min_r"] == 0.35

        cfg = build_symbol_runtime_config(
            {
                "V1_THETA_FLAT_EXIT_MINUTES": 180,
                "V1_THETA_FLAT_EXIT_MAX_R": 0.15,
                "V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES": 120,
                "V1_UNIVERSAL_UNDER_HALF_R_MIN_R": 0.5,
            },
            "GOLD MINI",
        )

        assert cfg["V1_THETA_FLAT_EXIT_MINUTES"] == 240
        assert cfg["V1_THETA_FLAT_EXIT_MAX_R"] == 0.2
        assert cfg["V1_UNIVERSAL_UNDER_HALF_R_WAIT_MINUTES"] == 90
        assert cfg["V1_UNIVERSAL_UNDER_HALF_R_MIN_R"] == 0.35


def test_fixed_risk_trade_plan_prefers_saved_percentages():
    params = Version1TradingParams(fixed_stop_loss_pct=2.5, fixed_target_price_pct=5.0)
    plan = build_trade_plan(
        "LONG",
        entry_price=100.0,
        highs_5m=[101.0, 102.0],
        lows_5m=[99.0, 98.0],
        atr_now=1.0,
        tier="TIER_1",
        params=params,
    )
    assert plan.stop_price == 97.5
    assert plan.target_price == 105.0
    assert plan.stop_detail == "fixed_pct_2.5"
    assert plan.target_detail == "fixed_target_pct_5"


def test_fixed_risk_allows_hundred_percent_boundary(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        row, _created = update_timeframe_setting(
            db.session,
            "SENSEX",
            use_fixed_stop_loss=True,
            fixed_stop_loss_pct=100,
            use_fixed_target_price=True,
            fixed_target_price_pct=100,
        )
        db.session.commit()

        assert row is not None
        assert row.fixed_stop_loss_pct == 100
        assert row.fixed_target_price_pct == 100
