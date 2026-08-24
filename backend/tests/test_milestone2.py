from datetime import datetime, timezone
from types import SimpleNamespace

from flask import Flask

from app.extensions import db
from app.models import DailyTradingLedger
from app.services.order_execution.entry_stack import evaluate_six_condition_stack
from app.services.order_execution.exit_engine import evaluate_exit_version1
from app.services.order_execution.greeks_gate import GreeksThresholds, evaluate_greeks_gate
from app.services.order_execution.ledger_service import entering_red_streak
from app.services.order_execution.risk_stack import effective_risk_fraction
from app.services.order_execution.time_sessions import session_allowed, time_risk_multiplier
from app.services.order_execution.trade_plan import build_trade_plan
from app.services.order_execution.version1_spec import Version1TradingParams
from app.timeframe_policy import TimeframePolicy
from app.services.regime_engine import RegimeDecision
from app.services.orchestrator import TradingOrchestrator


def _make_app(tmp_path):
    app = Flask(__name__)
    db_path = (tmp_path / "milestone2.db").as_posix()
    app.config.update(
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(app)
    with app.app_context():
        db.create_all()
    return app


def test_session_allowed_ist_regular_hours():
    # 2026-06-01 04:00 UTC = 09:30 IST
    dt = datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc)
    ok, _ = session_allowed(dt, "Asia/Kolkata")
    assert ok is True


def test_session_disallowed_before_open():
    dt = datetime(2026, 6, 1, 3, 0, tzinfo=timezone.utc)
    ok, reason = session_allowed(dt, "Asia/Kolkata")
    assert ok is False
    assert reason == "outside_regular_session_nse"


def test_time_risk_multiplier_opening_band():
    dt = datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc)
    mult, name = time_risk_multiplier(dt, "Asia/Kolkata")
    assert mult == 1.0
    assert name == "opening"


def test_allow_outside_session_bypasses_gate():
    dt = datetime(2026, 6, 1, 3, 0, tzinfo=timezone.utc)  # 08:30 IST
    ok, reason = session_allowed(dt, "Asia/Kolkata", allow_outside_session=True)
    assert ok is True
    assert "V1_ALLOW_OUTSIDE_SESSION" in reason
    mult, band = time_risk_multiplier(dt, "Asia/Kolkata", allow_outside_session=True)
    assert mult == 1.0
    assert band == "sandbox_override"


def test_effective_risk_fraction_compounds_tier_time_daily():
    params = Version1TradingParams()
    # Tier 1 base 2%, opening 1.0, no red days 1.0
    eff = effective_risk_fraction("TIER_1", 1.0, 0, params)
    assert abs(eff - 0.02) < 1e-9
    eff_red = effective_risk_fraction("TIER_1", 1.0, 1, params)
    assert abs(eff_red - 0.02 * 0.75) < 1e-9


def test_entry_stack_regime_gate_tier3():
    decision = RegimeDecision(
        tier="TIER_3",
        macro_direction="RANGE",
        confirmation_passed=False,
        details={},
    )
    n = 50
    highs = [100 + i * 0.1 for i in range(n)]
    lows = [99.5 + i * 0.1 for i in range(n)]
    closes = [99.8 + i * 0.1 for i in range(n)]
    params = Version1TradingParams()
    steps, _, proposed_side = evaluate_six_condition_stack(
        decision,
        highs,
        lows,
        closes,
        datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        "Asia/Kolkata",
        params,
        trades_today=0,
        open_trades=0,
        portfolio_exposure_pct=0.0,
        day_pnl_pct=0.0,
        consecutive_red_days=0,
        loss_trades_today=0,
        max_trades_per_day_config=3,
    )
    assert steps[0].key == "regime_alignment"
    assert steps[0].passed is False
    assert proposed_side is None


def test_entering_red_streak_chain():
    assert entering_red_streak(None, None) == 0
    assert entering_red_streak(-1.0, 0) == 1
    assert entering_red_streak(-1.0, 1) == 2
    assert entering_red_streak(10.0, 99) == 0


def test_greeks_gate_ok():
    th = GreeksThresholds()
    ok, _ = evaluate_greeks_gate({"delta": 0.5, "gamma": 0.05, "theta": -1.0}, th, skip_if_missing=False)
    assert ok is True


def test_greeks_gate_fail_theta():
    th = GreeksThresholds()
    ok, detail = evaluate_greeks_gate({"delta": 0.5, "gamma": 0.05, "theta": -2.5}, th, skip_if_missing=False)
    assert ok is False
    assert "theta" in detail


def test_exit_long_stop_hit():
    entry = 100.0
    stop = 99.0
    risk = entry - stop
    target = entry + 2.0 * risk
    params = Version1TradingParams()
    n = 30
    closes_m = [99.5 + i * 0.01 for i in range(n)]
    from app.services.order_execution.strategy_params import StrategyParams

    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=entry,
        current_stop_price=stop,
        target_price=target,
        risk_per_unit=risk,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 6, 1, 4, 0, tzinfo=timezone.utc),
        now_utc=datetime(2026, 6, 1, 4, 15, tzinfo=timezone.utc),
        bar_high=100.2,
        bar_low=98.9,
        bar_close=99.5,
        highs_5m=[100.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=closes_m,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(),
    )
    assert ex.should_exit is True
    assert ex.reason == "stop_hit"


def test_end_of_session_exit_is_disabled_for_sandbox_override():
    from app.services.order_execution.strategy_params import StrategyParams

    params = Version1TradingParams()
    n = 30
    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=100.0,
        current_stop_price=95.0,
        target_price=110.0,
        risk_per_unit=5.0,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 5, 25, 10, 10, tzinfo=timezone.utc),
        now_utc=datetime(2026, 5, 25, 10, 10, tzinfo=timezone.utc),
        bar_high=101.0,
        bar_low=99.0,
        bar_close=100.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=[100.5] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        enforce_end_of_session_exit=False,
        strategy_params=StrategyParams(),
    )
    assert ex.should_exit is False
    assert ex.reason == "hold"


def test_end_of_session_exit_remains_enabled_by_default():
    from app.services.order_execution.strategy_params import StrategyParams

    params = Version1TradingParams()
    n = 30
    ex = evaluate_exit_version1(
        side="LONG",
        tier_at_entry="TIER_2",
        entry_price=100.0,
        current_stop_price=95.0,
        target_price=110.0,
        risk_per_unit=5.0,
        trailing_armed=False,
        entry_time_utc=datetime(2026, 5, 25, 10, 10, tzinfo=timezone.utc),
        now_utc=datetime(2026, 5, 25, 10, 10, tzinfo=timezone.utc),
        bar_high=101.0,
        bar_low=99.0,
        bar_close=100.5,
        highs_5m=[101.0] * n,
        lows_5m=[99.0] * n,
        closes_5m=[100.5] * n,
        atr_5m=1.0,
        params=params,
        app_timezone="Asia/Kolkata",
        strategy_params=StrategyParams(),
    )
    assert ex.should_exit is True
    assert ex.reason == "end_of_session_15_00"


def test_greeks_gamma_ideal_cap():
    th = GreeksThresholds(gamma_max=0.08)
    ok, _ = evaluate_greeks_gate({"delta": 0.5, "gamma": 0.05, "theta": -1.0}, th, skip_if_missing=False)
    assert ok is True
    ok2, detail = evaluate_greeks_gate({"delta": 0.5, "gamma": 0.09, "theta": -1.0}, th, skip_if_missing=False)
    assert ok2 is False
    assert "gamma" in detail


def test_strike_ladder_tier1_long_prefers_itm_first():
    from app.services.order_execution.strike_resolver import strike_ladder_version1

    spot = 25123.0
    ladder = strike_ladder_version1("LONG", spot, "TIER_1", 50)
    assert ladder[0] < ladder[1] <= spot + 50


def test_atm_strike_rounding():
    from app.services.order_execution.strike_resolver import atm_strike

    assert atm_strike(25123.0, 50) == 25100.0
def test_trade_plan_structural_long():
    params = Version1TradingParams()
    n = 40
    highs = [101.0 + i * 0.01 for i in range(n)]
    lows = [99.0 + i * 0.01 for i in range(n)]
    atr_now = 2.0
    entry = 105.0
    plan = build_trade_plan("LONG", entry, highs, lows, atr_now, "TIER_2", params)
    assert plan.risk_per_unit > 0
    assert plan.target_price > entry > plan.stop_price


def test_trade_plan_fixed_pct_long_stop():
    params = Version1TradingParams(fixed_stop_loss_pct=1.5)
    n = 40
    highs = [101.0 + i * 0.01 for i in range(n)]
    lows = [99.0 + i * 0.01 for i in range(n)]
    atr_now = 2.0
    entry = 24000.0
    plan = build_trade_plan("LONG", entry, highs, lows, atr_now, "TIER_1", params)
    expected_stop = entry * (1.0 - 0.015)
    assert abs(plan.stop_price - expected_stop) < 1e-9
    assert plan.stop_detail == "fixed_pct_1.5"
    assert plan.target_r_multiple == 2.0
    assert abs(plan.target_price - (entry + 2.0 * plan.risk_per_unit)) < 1e-9
    assert plan.target_price > entry > plan.stop_price


def test_trade_plan_fixed_pct_short_stop():
    params = Version1TradingParams(fixed_stop_loss_pct=2.0)
    n = 40
    highs = [101.0 + i * 0.01 for i in range(n)]
    lows = [99.0 + i * 0.01 for i in range(n)]
    atr_now = 2.0
    entry = 24000.0
    plan = build_trade_plan("SHORT", entry, highs, lows, atr_now, "TIER_2", params)
    expected_stop = entry * (1.0 + 0.02)
    assert abs(plan.stop_price - expected_stop) < 1e-9
    assert plan.stop_detail == "fixed_pct_2"
    assert plan.target_r_multiple == 2.0
    assert abs(plan.target_price - (entry - 2.0 * plan.risk_per_unit)) < 1e-9
    assert plan.stop_price > entry > plan.target_price


def test_sandbox_unavailable_positions_does_not_claim_zero_realized_pnl():
    orchestrator = TradingOrchestrator.__new__(TradingOrchestrator)

    result = orchestrator._position_realized_from_broker(
        {"positions_unavailable": True, "day": []},
        "NIFTY 24000 CE 26 MAY 26",
    )

    assert result is None


def test_synthetic_dry_run_realized_pnl_tracks_underlying_direction():
    orchestrator = TradingOrchestrator.__new__(TradingOrchestrator)

    long_pnl = orchestrator._synthetic_dry_run_realized_pnl(
        side="LONG",
        entry_underlying_price=100.0,
        exit_underlying_price=102.0,
        quantity_contracts=75,
    )
    short_pnl = orchestrator._synthetic_dry_run_realized_pnl(
        side="SHORT",
        entry_underlying_price=100.0,
        exit_underlying_price=98.0,
        quantity_contracts=75,
    )
    losing_short = orchestrator._synthetic_dry_run_realized_pnl(
        side="SHORT",
        entry_underlying_price=100.0,
        exit_underlying_price=101.0,
        quantity_contracts=75,
    )

    assert long_pnl == 150.0
    assert short_pnl == 150.0
    assert losing_short == -75.0


def test_hard_order_cap_blocks_from_fresh_ledger(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        ledger = DailyTradingLedger(
            id=1,
            symbol="NIFTY",
            session_date=datetime(2026, 6, 1, tzinfo=timezone.utc).date(),
            trades_opened_count=3,
            realized_pnl_inr=0.0,
            starting_equity_inr=1_000_000.0,
            consecutive_red_days=0,
            loss_trades_today=0,
            estimated_exposure_inr=0.0,
        )
        db.session.add(ledger)
        db.session.commit()

        orchestrator = TradingOrchestrator.__new__(TradingOrchestrator)
        orchestrator.logger = SimpleNamespace(critical=lambda *args, **kwargs: None)
        orchestrator._log_event = lambda *args, **kwargs: None

        ok, reason, detail = orchestrator._hard_order_cap_allows_open(
            symbol="NIFTY",
            cfg={"MAX_TRADES_PER_DAY": 3, "V1_MAX_LOSS_TRADES_PER_DAY": 2},
            ledger=ledger,
            cycle_time=datetime(2026, 6, 1, 5, 0, tzinfo=timezone.utc),
        )

        assert ok is False
        assert reason == "max_trades_per_day"
        assert detail["trades_today"] == 3
        assert detail["max_trades_per_day"] == 3


def test_hard_order_cap_blocks_after_loss_limit(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        ledger = DailyTradingLedger(
            id=1,
            symbol="NIFTY",
            session_date=datetime(2026, 6, 1, tzinfo=timezone.utc).date(),
            trades_opened_count=1,
            realized_pnl_inr=-100.0,
            starting_equity_inr=1_000_000.0,
            consecutive_red_days=0,
            loss_trades_today=2,
            estimated_exposure_inr=0.0,
        )
        db.session.add(ledger)
        db.session.commit()

        orchestrator = TradingOrchestrator.__new__(TradingOrchestrator)
        orchestrator.logger = SimpleNamespace(critical=lambda *args, **kwargs: None)
        orchestrator._log_event = lambda *args, **kwargs: None

        ok, reason, detail = orchestrator._hard_order_cap_allows_open(
            symbol="NIFTY",
            cfg={"MAX_TRADES_PER_DAY": 3, "V1_MAX_LOSS_TRADES_PER_DAY": 2},
            ledger=ledger,
            cycle_time=datetime(2026, 6, 1, 5, 0, tzinfo=timezone.utc),
        )

        assert ok is False
        assert reason == "max_loss_trades_per_day"
        assert detail["loss_trades_today"] == 2


def test_classify_symbol_uses_db_4h_after_sync_before_live_window():
    class _Provider:
        def __init__(self):
            self.calls = 0

        def fetch_closed_candles(self, symbol, timeframe, count, now):
            self.calls += 1
            return [
                SimpleNamespace(
                    open_time=now,
                    high=101.0,
                    low=99.0,
                    close=100.0,
                )
            ]

    class _Pipeline:
        def __init__(self):
            self.provider = _Provider()

        def get_recent_candles(self, symbol, timeframe, limit):
            if timeframe == "5m":
                out = []
                base = 200.0
                for i in range(20):
                    out.append(
                        SimpleNamespace(
                            high=base + 2 + i * 0.1,
                            low=base - 2 + i * 0.1,
                            close=base + i * 0.1,
                        )
                    )
                return out
            if timeframe == "4h":
                out = []
                base = datetime(2026, 5, 26, 3, 15, tzinfo=timezone.utc)
                for i in range(10):
                    out.append(
                        SimpleNamespace(
                            open_time=base.replace(hour=(3 + i * 4) % 24),
                            high=25000.0 + i,
                            low=24900.0 + i,
                            close=24950.0 + i,
                        )
                    )
                return out
            if timeframe == "1h":
                out = []
                base = datetime(2026, 5, 26, 3, 15, tzinfo=timezone.utc)
                for i in range(10):
                    out.append(
                        SimpleNamespace(
                            open_time=base.replace(hour=(3 + i) % 24),
                            high=25000.0 + i,
                            low=24900.0 + i,
                            close=24950.0 + i,
                        )
                    )
                return out
            if timeframe == "15m":
                out = []
                base = datetime(2026, 5, 26, 3, 15, tzinfo=timezone.utc)
                for i in range(10):
                    out.append(
                        SimpleNamespace(
                            open_time=base.replace(minute=(15 + i * 15) % 60),
                            high=25000.0 + i,
                            low=24900.0 + i,
                            close=24950.0 + i,
                        )
                    )
                return out
            if timeframe == "1m":
                out = []
                base = datetime(2026, 5, 26, 3, 15, tzinfo=timezone.utc)
                for i in range(10):
                    out.append(
                        SimpleNamespace(
                            open_time=base.replace(minute=(15 + i) % 60),
                            high=25000.0 + i,
                            low=24900.0 + i,
                            close=24950.0 + i,
                        )
                    )
                return out
            return []

    class _Buffers:
        def push_many(self, symbol, timeframe, candles):
            return None

    class _RegimeEngine:
        def classify(
            self,
            atr_5m,
            policy,
            close_1h=None,
            close_2h=None,
            close_4h=None,
            close_1d=None,
            close_15m=None,
            close_10m=None,
            close_1m=None,
            atr_10m=None,
        ):
            return RegimeDecision(
                tier="TIER_2",
                macro_direction="UP",
                confirmation_passed=True,
                details={},
            )

    orchestrator = TradingOrchestrator.__new__(TradingOrchestrator)
    orchestrator.pipeline = _Pipeline()
    orchestrator.buffers = _Buffers()
    orchestrator.regime_engine = _RegimeEngine()
    orchestrator.logger = SimpleNamespace(warning=lambda *args, **kwargs: None)
    orchestrator.app = SimpleNamespace(
        config={
            "BUFFER_SIZE": 100,
            "V1_STRICT_4H_REGIME_STEP": False,
            "TRADING_INSTRUMENT": "NIFTY",
            "SYMBOLS": "NIFTY",
            "TIMEFRAME_POLICY": TimeframePolicy(
                use_4h_macro=True,
                use_2h_macro=False,
                use_1h_macro=False,
                use_4h=False,
                use_2h=False,
                use_1h=True,
                use_15m=True,
                use_1m=False,
            ),
        }
    )
    state = SimpleNamespace(last_regime_classification_4h_open_time=None)

    decision, latest = orchestrator._classify_symbol(
        symbol="NIFTY",
        state=state,
        cycle_time=datetime(2026, 5, 26, 5, 5, tzinfo=timezone.utc),
    )

    assert decision.tier == "TIER_2"
    assert decision.details.get("regime_candles_source") == "db_4h_after_sync"
    assert decision.details.get("regime_candles_source_10m") == "kite_live_10m_macro"
    assert orchestrator.pipeline.provider.calls == 1
    assert latest is not None


