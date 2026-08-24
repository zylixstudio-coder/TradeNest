"""Daily IST ledger: trades opened, realized PnL, exposure, consecutive red-day streak."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from ...models import BotRuntimeState, DailyTradingLedger, Position


def ist_calendar_date(now_utc: datetime, tz_name: str) -> date:
    return now_utc.astimezone(ZoneInfo(tz_name)).date()


def entering_red_streak(prev_realized_pnl: float | None, prev_entering_streak: int | None) -> int:
    """Streak of losing **completed** sessions before the new session opens."""
    if prev_realized_pnl is None:
        return 0
    if prev_realized_pnl < 0:
        return (prev_entering_streak or 0) + 1
    return 0


def green_day_streak_adjustment(prev_realized_pnl: float | None, prev_entering_streak: int | None) -> int:
    """
    Version_1 §7 gradual restore: after a **green** (non-loss) session, reduce red streak by 1
    instead of resetting to zero immediately.
    """
    if prev_realized_pnl is None:
        return 0
    if prev_realized_pnl < 0:
        return (prev_entering_streak or 0) + 1
    return max(0, (prev_entering_streak or 0) - 1)


def get_or_create_daily_ledger(
    session: Session,
    now_utc: datetime,
    tz_name: str,
    *,
    symbol: str = "NIFTY",
    default_starting_equity_inr: float,
    green_gradual_restore: bool = False,
) -> tuple[DailyTradingLedger, bool]:
    d = ist_calendar_date(now_utc, tz_name)
    sym = (symbol or "NIFTY").strip().upper()
    try:
        row = session.query(DailyTradingLedger).filter_by(session_date=d, symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError):
        row = session.query(DailyTradingLedger).filter_by(session_date=d).one_or_none()
    if row:
        return row, False

    prev_d = d - timedelta(days=1)
    try:
        prev = session.query(DailyTradingLedger).filter_by(session_date=prev_d, symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError):
        prev = session.query(DailyTradingLedger).filter_by(session_date=prev_d).one_or_none()

    prev_realized = prev.realized_pnl_inr if prev else None
    prev_streak = prev.consecutive_red_days if prev else None
    if green_gradual_restore:
        streak = green_day_streak_adjustment(prev_realized, prev_streak)
    else:
        streak = entering_red_streak(prev_realized, prev_streak)

    if prev and prev.starting_equity_inr is not None:
        starting = float(prev.starting_equity_inr) + float(prev.realized_pnl_inr)
    else:
        starting = float(default_starting_equity_inr)

    row = DailyTradingLedger(
        symbol=sym,
        session_date=d,
        trades_opened_count=0,
        realized_pnl_inr=0.0,
        starting_equity_inr=starting,
        consecutive_red_days=streak,
        loss_trades_today=0,
        estimated_exposure_inr=0.0,
    )
    session.add(row)
    session.flush()
    return row, True


def mark_to_market_equity_inr(
    ledger: DailyTradingLedger,
    unrealized_pnl_inr: float,
    default_equity_inr: float,
) -> float:
    """Session open equity + today's realized + unrealized (marks milestones §8 drawdown)."""
    start = ledger.starting_equity_inr
    if start is None or start <= 0:
        start = float(default_equity_inr)
    else:
        start = float(start)
    return start + float(ledger.realized_pnl_inr) + float(unrealized_pnl_inr)


def touch_peak_drawdown(
    session: Session,
    current_equity_inr: float,
    *,
    symbol: str = "NIFTY",
) -> tuple[float, float]:
    """Raise peak equity to ``current_equity_inr`` when higher; return ``(peak, drawdown_pct)``."""
    sym = (symbol or "NIFTY").strip().upper()
    try:
        row = session.query(BotRuntimeState).filter_by(symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError):
        row = session.query(BotRuntimeState).filter_by(id=1).one_or_none()
    if row is None:
        row = BotRuntimeState(symbol=sym, peak_equity_inr=float(current_equity_inr))
        session.add(row)
    else:
        row.peak_equity_inr = max(float(row.peak_equity_inr), float(current_equity_inr))
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        row = session.query(BotRuntimeState).filter_by(symbol=sym).one_or_none()
        if row is None:
            next_id = (session.query(func.coalesce(func.max(BotRuntimeState.id), 0)).scalar() or 0) + 1
            row = BotRuntimeState(id=int(next_id), symbol=sym, peak_equity_inr=float(current_equity_inr))
            session.add(row)
            session.flush()
        else:
            row.peak_equity_inr = max(float(row.peak_equity_inr), float(current_equity_inr))
            session.flush()
    peak = float(row.peak_equity_inr)
    dd = max(0.0, (peak - float(current_equity_inr)) / peak) if peak > 1e-12 else 0.0
    return peak, dd


def count_open_positions(session: Session, symbol: str | None = None) -> int:
    q = session.query(Position).filter_by(status="OPEN")
    if symbol:
        q = q.filter_by(symbol=symbol)
    return q.count()


def risk_budget_inr(risk_per_unit: float, quantity_lots: int, index_lot_size: int) -> float:
    """Approximate max risk in INR for index move from entry to stop (points × lots × lot size)."""
    return float(risk_per_unit) * float(quantity_lots) * float(index_lot_size)


def ledger_equity_inr(ledger: DailyTradingLedger, default_equity: float) -> float:
    base = ledger.starting_equity_inr
    if base is None or base <= 0:
        return float(default_equity)
    return float(base)


def metrics_for_signal_engine(
    ledger: DailyTradingLedger,
    *,
    open_trades: int,
    estimated_exposure_inr: float,
    unrealized_pnl_inr: float,
    default_equity_inr: float,
) -> dict[str, Any]:
    equity = ledger_equity_inr(ledger, default_equity_inr)
    exposure_pct = (estimated_exposure_inr / equity) if equity > 0 else 0.0
    day_pnl_inr = float(ledger.realized_pnl_inr) + float(unrealized_pnl_inr)
    day_pnl_pct = (day_pnl_inr / equity) if equity > 0 else 0.0
    return {
        "trades_today": int(ledger.trades_opened_count),
        "open_trades": open_trades,
        "portfolio_exposure_pct": exposure_pct,
        "day_pnl_pct": day_pnl_pct,
        "consecutive_red_days": int(ledger.consecutive_red_days),
        "loss_trades_today": int(getattr(ledger, "loss_trades_today", 0)),
    }


def apply_open_trade(
    session: Session,
    ledger: DailyTradingLedger,
    *,
    risk_budget_inr_val: float,
) -> None:
    ledger.trades_opened_count = int(ledger.trades_opened_count) + 1
    ledger.estimated_exposure_inr = float(ledger.estimated_exposure_inr) + float(risk_budget_inr_val)


def apply_close_trade(
    session: Session,
    ledger: DailyTradingLedger,
    *,
    risk_budget_inr_val: float,
    realized_pnl_inr: float,
) -> None:
    ledger.estimated_exposure_inr = max(
        0.0, float(ledger.estimated_exposure_inr) - float(risk_budget_inr_val)
    )
    ledger.realized_pnl_inr = float(ledger.realized_pnl_inr) + float(realized_pnl_inr)
    if float(realized_pnl_inr) < -1e-9:
        lt = int(getattr(ledger, "loss_trades_today", 0))
        ledger.loss_trades_today = lt + 1
