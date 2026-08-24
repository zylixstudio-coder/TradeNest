"""Version 1 §8 upward compounding (extra lots) + §13 week-1 / feature flags."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from ...models import BotRuntimeState, Position


def _truthy(cfg: dict[str, Any], key: str, default: bool) -> bool:
    v = cfg.get(key, default)
    if isinstance(v, bool):
        return v
    return str(v).lower() == "true"


def _runtime_row(session: Session, symbol: str) -> BotRuntimeState:
    sym = (symbol or "NIFTY").strip().upper()
    try:
        row = session.query(BotRuntimeState).filter_by(symbol=sym).one_or_none()
    except (OperationalError, ProgrammingError):
        row = session.query(BotRuntimeState).filter_by(id=1).one_or_none()
    if row is None:
        row = BotRuntimeState(symbol=sym, peak_equity_inr=0.0, v1_compound_extra_lots=0)
        session.add(row)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            row = session.query(BotRuntimeState).filter_by(symbol=sym).one_or_none()
            if row is None:
                next_id = (session.query(func.coalesce(func.max(BotRuntimeState.id), 0)).scalar() or 0) + 1
                row = BotRuntimeState(
                    id=int(next_id),
                    symbol=sym,
                    peak_equity_inr=0.0,
                    v1_compound_extra_lots=0,
                )
                session.add(row)
                session.flush()
    return row


def compound_extra_lots_for_sizing(session: Session, cfg: dict[str, Any], *, symbol: str = "NIFTY") -> int:
    """Extra whole lots from §8 milestones (0 during week-1 or when disabled)."""
    if _truthy(cfg, "V1_WEEK1_MODE", True):
        return 0
    if not _truthy(cfg, "V1_UPWARD_COMPOUNDING_ENABLED", False):
        return 0
    row = _runtime_row(session, symbol)
    return max(0, int(row.v1_compound_extra_lots or 0))


def last_n_closed_r_multiples(session: Session, n: int, *, symbol: str = "NIFTY") -> list[float]:
    sym = (symbol or "NIFTY").strip().upper()
    rows = (
        session.query(Position.r_multiple)
        .filter(
            Position.status == "CLOSED",
            Position.r_multiple.isnot(None),
            Position.symbol == sym,
        )
        .order_by(Position.closed_at_utc.desc())
        .limit(n)
        .all()
    )
    return [float(r[0]) for r in rows]


def maybe_step_v1_compound_after_close(
    session: Session,
    cfg: dict[str, Any],
    *,
    symbol: str = "NIFTY",
    equity_mtm_inr: float,
    peak_equity_inr: float,
) -> tuple[int, str]:
    """
    After a closed trade is persisted with ``r_multiple``, optionally add one extra lot step.

    Conditions (all required): upward enabled, not week-1 mode, drawdown from peak < 15%,
    equity ≥ anchor×(1+growth), last ``V1_COMPOUND_MIN_CLOSED_TRADES`` closed trades each R>0.
    """
    row = _runtime_row(session, symbol)
    extra = max(0, int(row.v1_compound_extra_lots or 0))

    if not _truthy(cfg, "V1_UPWARD_COMPOUNDING_ENABLED", False):
        return extra, "upward_disabled"
    if _truthy(cfg, "V1_WEEK1_MODE", True):
        return extra, "week1_mode"

    max_bonus = int(cfg.get("V1_MAX_COMPOUND_EXTRA_LOTS", 5))
    if extra >= max_bonus:
        return extra, "at_cap"

    peak = float(peak_equity_inr)
    eq = float(equity_mtm_inr)
    if peak <= 1e-9:
        return extra, "peak_unset"
    dd = max(0.0, (peak - eq) / peak)
    reduce_pct = float(cfg.get("V1_DRAWDOWN_REDUCE_LOT_PCT", 0.15))
    if dd >= reduce_pct - 1e-12:
        return extra, "drawdown_ge_15pct"

    growth = float(cfg.get("V1_COMPOUND_EQUITY_GROWTH_FRAC", 0.05))
    default_anchor = float(cfg.get("STARTING_EQUITY_INR", 1_000_000))
    anchor = row.v1_compound_anchor_equity_inr
    if anchor is None or anchor <= 0:
        anchor = default_anchor
        row.v1_compound_anchor_equity_inr = anchor
        session.flush()

    if eq < float(anchor) * (1.0 + growth) - 1e-9:
        return extra, "growth_not_met"

    need = int(cfg.get("V1_COMPOUND_MIN_CLOSED_TRADES", 20))
    rs = last_n_closed_r_multiples(session, need, symbol=symbol)
    if len(rs) < need:
        return extra, f"need_{need}_closed_with_r"
    if any(r <= 1e-12 for r in rs):
        return extra, "not_all_r_positive"

    row.v1_compound_extra_lots = extra + 1
    row.v1_compound_anchor_equity_inr = eq
    session.flush()
    return int(row.v1_compound_extra_lots), "stepped"
