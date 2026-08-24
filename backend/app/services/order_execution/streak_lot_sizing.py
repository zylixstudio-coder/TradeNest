"""Lot ladder from closed trades: start at base; each win +1 lot; each loss −1 lot (capped)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ...models import Position


def _truthy(cfg: dict[str, Any], key: str, default: bool) -> bool:
    v = cfg.get(key, default)
    if isinstance(v, bool):
        return v
    return str(v).lower() == "true"


def count_consecutive_wins_from_last_closed(session: Session, *, symbol: str = "NIFTY") -> int:
    """Wins at the tail of closed-trade history (newest first); stops at first non-win."""
    sym = (symbol or "NIFTY").strip().upper()
    rows = (
        session.query(Position.realized_pnl_inr)
        .filter(
            Position.status == "CLOSED",
            Position.realized_pnl_inr.isnot(None),
            Position.symbol == sym,
        )
        .order_by(Position.closed_at_utc.desc())
        .all()
    )
    streak = 0
    for (pnl,) in rows:
        if float(pnl) > 1e-9:
            streak += 1
        else:
            break
    return streak


def _closed_pnls_chronological(session: Session, *, symbol: str = "NIFTY") -> list[float]:
    sym = (symbol or "NIFTY").strip().upper()
    rows = (
        session.query(Position.realized_pnl_inr)
        .filter(
            Position.status == "CLOSED",
            Position.realized_pnl_inr.isnot(None),
            Position.symbol == sym,
        )
        .order_by(Position.closed_at_utc.asc())
        .all()
    )
    return [float(pnl) for (pnl,) in rows]


def ladder_lots_from_closed_history(
    closed_pnls_oldest_first: list[float],
    *,
    base_lots: int,
    max_lots: int,
) -> tuple[int, str]:
    """
    Replay closed PnL oldest → newest to get lots for the *next* open.

    - Start at ``base_lots`` (default 1) before any closes.
    - Each winning close: +1 lot (capped at ``max_lots``).
    - Each losing close: −1 lot (floored at ``base_lots``).
    """
    base = max(1, int(base_lots))
    cap = max(base, int(max_lots))
    current = base
    if not closed_pnls_oldest_first:
        return current, f"ladder_start lots={current} (no_closed_trades)"

    for i, pnl in enumerate(closed_pnls_oldest_first, start=1):
        if pnl > 1e-9:
            current = min(cap, current + 1)
        else:
            current = max(base, current - 1)

    last = closed_pnls_oldest_first[-1]
    last_tag = "win" if last > 1e-9 else "loss"
    return current, (
        f"ladder_after_{len(closed_pnls_oldest_first)}_closes "
        f"last={last_tag} lots={current} (base={base} max={cap})"
    )


def lots_from_win_streak(session: Session, cfg: dict[str, Any], *, symbol: str = "NIFTY") -> tuple[int, str]:
    """
    When ``V1_STREAK_LOT_SIZING_ENABLED``:

    First trade uses base lots (default 1). Each closed win steps up one lot;
    each closed loss steps down one lot, between base and max (default 5).
    """
    base = max(1, int(cfg.get("V1_STREAK_BASE_LOTS", cfg.get("DEFAULT_QUANTITY_LOTS", 1))))
    max_lots = max(base, int(cfg.get("V1_STREAK_MAX_LOTS", 5)))

    if not _truthy(cfg, "V1_STREAK_LOT_SIZING_ENABLED", False):
        return base, "streak_disabled"

    pnls = _closed_pnls_chronological(session, symbol=symbol)
    return ladder_lots_from_closed_history(pnls, base_lots=base, max_lots=max_lots)
