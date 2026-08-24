from __future__ import annotations

from ..extensions import db
from ..models import Candle

ALLOWED_TIMEFRAMES = frozenset({"5m", "10m", "1h", "2h", "4h"})


def recent_candles_summary(symbol: str, timeframe: str, limit: int) -> tuple[dict | None, tuple[str, int] | None]:
    """
    Fetch last `limit` candles for symbol/timeframe (newest last). Returns (payload, None)
    or (None, (error_message, http_status)).
    """
    if timeframe not in ALLOWED_TIMEFRAMES:
        return None, ("timeframe must be one of 5m, 10m, 1h, 2h, 4h", 400)

    limit = max(1, min(limit, 200))
    rows = (
        Candle.query.filter_by(symbol=symbol, timeframe=timeframe)
        .order_by(Candle.open_time.desc())
        .limit(limit)
        .all()
    )
    rows = list(reversed(rows))

    bars = [
        {
            "open_time": row.open_time.isoformat(),
            "close_time": row.close_time.isoformat(),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "volume": row.volume,
            "is_closed": row.is_closed,
        }
        for row in rows
    ]
    lows = [row.low for row in rows]
    highs = [row.high for row in rows]

    summary = {
        "count": len(rows),
        "min_low": min(lows) if lows else None,
        "max_high": max(highs) if highs else None,
        "span_high_low": (max(highs) - min(lows)) if lows else None,
    }

    payload = {
        "symbol": symbol,
        "timeframe": timeframe,
        "limit_requested": limit,
        "bars": bars,
        "summary": summary,
    }
    return payload, None
