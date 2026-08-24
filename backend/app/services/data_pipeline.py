from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert

from ..extensions import db
from ..models import Candle
from .dto import CandleDTO
from .indicators import ICHIMOKU_MIN_BARS
from .providers.base import CandleDataProvider


class DataPipeline:
    def __init__(self, provider: CandleDataProvider) -> None:
        self.provider = provider

    def sync_timeframe(self, symbol: str, timeframe: str, now: datetime | None = None) -> int:
        now = now or datetime.now(timezone.utc)
        if timeframe == "4h":
            # NSE-aligned rebuild: replace entire 4h series so stale misaligned bars cannot linger.
            count = max(100, 80, ICHIMOKU_MIN_BARS)
        elif timeframe == "2h":
            # Session-aligned 2h bars are aggregated from 1h bars; rebuild to avoid stale buckets.
            count = max(120, ICHIMOKU_MIN_BARS)
        elif timeframe == "10m":
            # Session-aligned 10m bars are aggregated from 5m bars; rebuild to avoid stale buckets.
            count = max(120, ICHIMOKU_MIN_BARS)
        elif timeframe == "1m":
            count = 400
        elif timeframe == "15m":
            count = 80
        elif timeframe == "30m":
            count = 100
        elif timeframe == "1d":
            count = 180
        else:
            count = 100 if timeframe == "5m" else 80
        candles = self.provider.fetch_closed_candles(symbol, timeframe, count, now)
        if timeframe in {"4h", "2h", "10m"}:
            Candle.query.filter_by(symbol=symbol, timeframe=timeframe).delete()
            db.session.flush()
        self._upsert_candles(candles)
        return len(candles)

    def get_recent_candles(self, symbol: str, timeframe: str, limit: int) -> list[Candle]:
        return (
            Candle.query.filter_by(symbol=symbol, timeframe=timeframe, is_closed=True)
            .order_by(Candle.open_time.desc())
            .limit(limit)
            .all()[::-1]
        )

    def assess_data_quality(self, symbol: str, timeframe: str, limit: int = 30) -> dict:
        candles = self.get_recent_candles(symbol, timeframe, limit)
        if len(candles) < 2:
            return {"ok": False, "gaps": 0, "late_seconds": None, "reason": "insufficient_candles"}

        expected_step = {
            "1m": 60,
            "5m": 300,
            "15m": 900,
            "30m": 1800,
            "1h": 3600,
            "2h": 7200,
            "10m": 600,
            "4h": 14400,
            "1d": 86400,
        }[timeframe]
        max_gap_seconds = expected_step * (4 if timeframe == "1d" else 1)
        gaps = 0
        for prev, curr in zip(candles, candles[1:]):
            diff = int((curr.open_time - prev.open_time).total_seconds())
            if diff > max_gap_seconds:
                gaps += 1

        expected_latest_close = candles[-1].close_time
        late_seconds = int((datetime.now(timezone.utc) - expected_latest_close).total_seconds())
        ok = gaps == 0
        return {"ok": ok, "gaps": gaps, "late_seconds": late_seconds, "reason": None}

    def _upsert_candles(self, candles: list[CandleDTO]) -> None:
        for candle in candles:
            stmt = insert(Candle).values(
                symbol=candle.symbol,
                timeframe=candle.timeframe,
                open_time=candle.open_time,
                close_time=candle.close_time,
                open=candle.open,
                high=candle.high,
                low=candle.low,
                close=candle.close,
                volume=candle.volume,
                is_closed=candle.is_closed,
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_candle_symbol_tf_time",
                set_={
                    "close_time": candle.close_time,
                    "open": candle.open,
                    "high": candle.high,
                    "low": candle.low,
                    "close": candle.close,
                    "volume": candle.volume,
                    "is_closed": candle.is_closed,
                },
            )
            db.session.execute(stmt)
        db.session.commit()
