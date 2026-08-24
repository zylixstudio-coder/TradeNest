"""
Replay Milestone 2 signal evaluation over historical 5m candles stored in the DB.

Usage (from ``backend`` directory with venv active):
  python scripts/replay_signals_from_db.py --symbol NIFTY --bars 400

Requires DATABASE_URL, populated ``candles`` (5m), and ``regime_snapshots`` with at least one row
for the symbol (uses latest snapshot as synthetic regime context).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_backend))
os.chdir(_backend)

os.environ.setdefault("ENABLE_LOOP", "false")

from dotenv import load_dotenv

load_dotenv(_backend / ".env")

from app import create_app  # noqa: E402
from app.models import Candle, RegimeSnapshot  # noqa: E402
from app.services.order_execution.signal_engine import evaluate_trade_signal  # noqa: E402
from app.services.regime_engine import RegimeDecision  # noqa: E402


def _default_symbol() -> str:
    from app.instrument_policy import normalize_underlying_symbols

    raw = os.getenv("SYMBOLS", "NIFTY")
    syms = normalize_underlying_symbols([x for x in raw.split(",") if x.strip()])
    return syms[0]


def main() -> None:
    p = argparse.ArgumentParser(description="Replay signals from DB candles (read-only).")
    p.add_argument("--symbol", default=_default_symbol())
    p.add_argument("--bars", type=int, default=400, help="Rolling window length (min ~80).")
    p.add_argument("--step", type=int, default=1, help="Advance this many bars between evaluations.")
    args = p.parse_args()

    app = create_app(debug=False)
    sym = args.symbol.strip().upper()
    win = max(80, args.bars)

    with app.app_context():
        snap = (
            RegimeSnapshot.query.filter_by(symbol=sym)
            .order_by(RegimeSnapshot.snapshot_time.desc())
            .first()
        )
        if not snap:
            print(f"No regime_snapshots for {sym}; run at least one regime cycle first.", file=sys.stderr)
            sys.exit(1)

        decision = RegimeDecision(
            tier=snap.tier,
            macro_direction=snap.macro_direction,
            confirmation_passed=snap.confirmation_passed,
            details=snap.details or {},
        )

        candles = (
            Candle.query.filter_by(symbol=sym, timeframe="5m", is_closed=True)
            .order_by(Candle.open_time.desc())
            .limit(win)
            .all()[::-1]
        )
        if len(candles) < 80:
            print(f"Need ≥80 closed 5m candles for {sym}, have {len(candles)}.", file=sys.stderr)
            sys.exit(1)

        cfg = dict(app.config)

        def fetch_greeks(_side: str):
            return None, None

        passes = 0
        for end in range(80, len(candles) + 1, max(1, args.step)):
            chunk = candles[:end]
            highs = [float(c.high) for c in chunk]
            lows = [float(c.low) for c in chunk]
            closes = [float(c.close) for c in chunk]
            ev = evaluate_trade_signal(
                decision,
                highs,
                lows,
                closes,
                chunk[-1].close_time,
                cfg.get("APP_TIMEZONE", "Asia/Kolkata"),
                cfg,
                trades_today=0,
                open_trades=0,
                portfolio_exposure_pct=0.0,
                day_pnl_pct=0.0,
                consecutive_red_days=0,
                loss_trades_today=0,
                fetch_option_greeks=fetch_greeks,
            )
            if ev.all_passed:
                passes += 1
                print(
                    json.dumps(
                        {
                            "bar_close_time": chunk[-1].close_time.isoformat(),
                            "all_passed": True,
                            "side": ev.proposed_side,
                            "plan": ev.trade_plan,
                        },
                        default=str,
                    )
                )

        print(f"Done. Bars considered up to {len(candles)}, full passes (with greeks skipped): {passes}", file=sys.stderr)

        gate_path = os.getenv("REPLAY_GATE_MARKER_PATH", "").strip() or str(_backend / ".replay_gate_ok")
        Path(gate_path).parent.mkdir(parents=True, exist_ok=True)
        Path(gate_path).write_text("ok\n", encoding="utf-8")
        print(f"Wrote replay gate marker (ENFORCE_REPLAY_GATE): {gate_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
