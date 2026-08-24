"""Session price series + bot entry/exit markers for dashboard chart."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..models import Candle, Position

CHART_TIMEFRAMES = frozenset({"1m", "5m", "10m", "15m", "30m", "1h", "2h", "4h", "1d"})
MAX_BAR_LIMIT = {
    "1m": 500,
    "5m": 500,
    "10m": 220,
    "15m": 220,
    "30m": 200,
    "1h": 200,
    "2h": 160,
    "4h": 120,
    "1d": 300,
}
HISTORY_LOOKBACK_DAYS = {"10m": 45, "1h": 45, "2h": 90, "4h": 120, "1d": 420}


def _normalize_timeframe(timeframe: str) -> str:
    tf = (timeframe or "5m").strip().lower()
    return tf if tf in CHART_TIMEFRAMES else "5m"


def _price_near_time(candles: list[Candle], at: datetime) -> float | None:
    if not candles:
        return None
    best: float | None = None
    for row in candles:
        if row.close_time <= at:
            best = float(row.close)
        else:
            break
    return best if best is not None else float(candles[0].close)


def _session_bounds_utc(
    app_timezone: str,
    session_date: date | None,
    *,
    now_utc: datetime | None = None,
) -> tuple[datetime, datetime]:
    """NSE cash session window for a calendar day (09:15–15:30 IST) as UTC bounds."""
    now_utc = now_utc or datetime.now(timezone.utc)
    tz = ZoneInfo(app_timezone)
    local_now = now_utc.astimezone(tz)
    d = session_date or local_now.date()
    start_local = datetime.combine(d, time(9, 15), tzinfo=tz)
    end_local = datetime.combine(d, time(15, 30), tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def build_trade_chart_payload(
    symbol: str,
    *,
    bar_limit: int,
    app_timezone: str,
    marker_lookback_days: int = 7,
    session_date: date | None = None,
    timeframe: str = "5m",
    before_time_utc: datetime | None = None,
) -> dict:
    """
    Returns OHLC series and buy/sell markers from ``positions``.
    ``timeframe`` is one of ``1m``, ``5m``, ``10m``, ``15m``, ``30m``, ``1h``, ``2h``, ``4h``, ``1d``.
    """
    timeframe = _normalize_timeframe(timeframe)
    max_lim = MAX_BAR_LIMIT[timeframe]
    bar_limit = max(20, min(bar_limit, max_lim))
    symbol = symbol.strip().upper()
    session_start, session_end = _session_bounds_utc(app_timezone, session_date)
    marker_cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, marker_lookback_days))

    positions = (
        Position.query.filter_by(symbol=symbol)
        .filter(Position.entry_time_utc >= marker_cutoff)
        .order_by(Position.entry_time_utc.asc())
        .all()
    )

    tz = ZoneInfo(app_timezone)
    if session_date is not None:
        day_start = datetime.combine(session_date, time.min, tzinfo=tz).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)

        def _on_day(pos: Position) -> bool:
            if day_start <= pos.entry_time_utc < day_end:
                return True
            if pos.closed_at_utc is not None and day_start <= pos.closed_at_utc < day_end:
                return True
            return False

        positions = [p for p in positions if _on_day(p)]

    markers: list[dict] = []
    marker_times: list[datetime] = []
    for pos in positions:
        # Rejected/cancelled entry rows are bookkeeping artifacts (no actual fill),
        # so they should not appear as BUY/SELL execution markers on the chart.
        if pos.exit_reason == "entry_rejected":
            continue
        marker_times.append(pos.entry_time_utc)
        markers.append(
            {
                "time": pos.entry_time_utc.isoformat(),
                "price": float(pos.entry_underlying_price),
                "kind": "buy",
                "side": pos.side,
                "lots": pos.quantity_lots,
                "option": pos.option_tradingsymbol,
                "position_id": pos.id,
            }
        )
        if pos.status == "CLOSED" and pos.closed_at_utc is not None:
            marker_times.append(pos.closed_at_utc)
            markers.append(
                {
                    "time": pos.closed_at_utc.isoformat(),
                    "price": float(pos.entry_underlying_price),
                    "kind": "sell",
                    "side": pos.side,
                    "lots": pos.quantity_lots,
                    "option": pos.option_tradingsymbol,
                    "position_id": pos.id,
                    "exit_reason": pos.exit_reason,
                    "realized_pnl_inr": pos.realized_pnl_inr,
                }
            )

    markers.sort(key=lambda m: m["time"])

    if before_time_utc is not None:
        if before_time_utc.tzinfo is None:
            before_time_utc = before_time_utc.replace(tzinfo=timezone.utc)
        else:
            before_time_utc = before_time_utc.astimezone(timezone.utc)
        rows_desc = (
            Candle.query.filter_by(symbol=symbol, timeframe=timeframe)
            .filter(Candle.open_time < before_time_utc)
            .order_by(Candle.open_time.desc())
            .limit(bar_limit + 1)
            .all()
        )
        has_more_history = len(rows_desc) > bar_limit
        if has_more_history:
            rows_desc = rows_desc[:bar_limit]
        rows = list(reversed(rows_desc))
    else:
        if timeframe in ("1h", "4h", "1d"):
            bar_to = session_end if session_date is not None else datetime.now(timezone.utc)
            bar_from = bar_to - timedelta(days=HISTORY_LOOKBACK_DAYS[timeframe])
        else:
            now_utc = datetime.now(timezone.utc)
            bar_from = session_start - timedelta(hours=1)
            bar_to = session_end + timedelta(hours=1)
            # For today's session, include bars up to now so live polling shows the latest close.
            local_today = now_utc.astimezone(tz).date()
            if session_date is None or session_date == local_today:
                bar_to = max(bar_to, now_utc + timedelta(minutes=5))
            if marker_times:
                bar_from = min(bar_from, min(marker_times) - timedelta(minutes=30))
                bar_to = max(bar_to, max(marker_times) + timedelta(minutes=30))

        rows = (
            Candle.query.filter_by(symbol=symbol, timeframe=timeframe)
            .filter(Candle.open_time >= bar_from)
            .filter(Candle.open_time <= bar_to)
            .order_by(Candle.open_time.asc())
            .all()
        )
        if len(rows) > bar_limit:
            rows = rows[-bar_limit:]
        has_more_history = False
        if rows:
            first_time = rows[0].open_time
            has_more_history = (
                Candle.query.filter_by(symbol=symbol, timeframe=timeframe)
                .filter(Candle.open_time < first_time)
                .first()
                is not None
            )

    # Attach underlying exit price once candles are loaded
    for m in markers:
        if m["kind"] == "sell":
            at = datetime.fromisoformat(m["time"].replace("Z", "+00:00"))
            px = _price_near_time(rows, at)
            if px is not None:
                m["price"] = px

    bars = [
        {
            # Bar open time (matches TradingView / Kite 5m label), not close time.
            "time": row.open_time.isoformat(),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
        }
        for row in rows
    ]

    last_close = bars[-1]["close"] if bars else None
    session_date_str = session_date.isoformat() if session_date else session_start.astimezone(
        ZoneInfo(app_timezone)
    ).date().isoformat()

    return {
        "symbol": symbol,
        "session_date": session_date_str,
        "session_start_utc": session_start.isoformat(),
        "session_end_utc": session_end.isoformat(),
        "timeframe": timeframe,
        "bars": bars,
        "markers": markers,
        "last_close": last_close,
        "bar_count": len(bars),
        "marker_count": len(markers),
        "has_more_history": bool(has_more_history),
        "earliest_bar_time_utc": bars[0]["time"] if bars else None,
    }
