from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from kiteconnect import KiteConnect

from ...instrument_profiles import get_instrument_profile
from ..dto import CandleDTO
from ..nse_session_candles import (
    aggregate_mcx_session_10m,
    aggregate_mcx_session_2h,
    aggregate_mcx_session_4h,
    aggregate_nse_session_10m,
    aggregate_nse_session_2h,
    aggregate_nse_session_4h,
)


class KiteDataProvider:
    def __init__(
        self,
        api_key: str,
        access_token: str,
        instrument_tokens: dict[str, int],
        app_timezone: str = "Asia/Kolkata",
    ) -> None:
        self.instrument_tokens = instrument_tokens
        self.exchange_tz = ZoneInfo(app_timezone)
        self.client = KiteConnect(api_key=api_key)
        self.client.set_access_token(access_token)

    def fetch_closed_candles(
        self, symbol: str, timeframe: str, count: int, now: datetime
    ) -> list[CandleDTO]:
        if symbol not in self.instrument_tokens:
            raise ValueError(f"Missing KITE instrument token mapping for symbol: {symbol}")
        profile = get_instrument_profile(symbol)

        if timeframe == "4h":
            # Hourly candles exist only during sessions; a wall-clock window of count*4 hours
            # yields far too few bars (~20× 4h). Pull a wide calendar range then aggregate.
            hourly = self._fetch_session_hourlies(symbol, now, calendar_days=120)
            return self._aggregate_to_4h(symbol, hourly, count, now, market=profile.market)
        if timeframe == "2h":
            # Session-aligned 2H bars are aggregated from 1H bars.
            hourly = self._fetch_session_hourlies(symbol, now, calendar_days=90)
            return self._aggregate_to_2h(symbol, hourly, count, now, market=profile.market)
        if timeframe == "10m":
            # Session-aligned 10M bars are aggregated from 5M bars.
            five_minute = self._fetch_session_5m(symbol, now, calendar_days=45)
            return self._aggregate_to_10m(symbol, five_minute, count, now, market=profile.market)

        if timeframe == "1m":
            raw = self._fetch_1m_session(symbol, now)
            return [self._to_candle(symbol, timeframe, row) for row in raw[-count:]]
        if timeframe == "1d":
            raw = self._fetch_kite_candles(symbol, "day", count, now)
            return [self._to_candle(symbol, timeframe, row) for row in raw]

        interval = {"5m": "5minute", "15m": "15minute", "30m": "30minute", "1h": "60minute"}[timeframe]
        raw = self._fetch_kite_candles(symbol, interval, count, now)
        return [self._to_candle(symbol, timeframe, row) for row in raw]

    def _fetch_kite_candles(
        self, symbol: str, interval: str, count: int, now: datetime
    ) -> list[dict]:
        instrument_token = self.instrument_tokens[symbol]
        end_local = now.astimezone(self.exchange_tz).replace(second=0, microsecond=0)
        minutes_per = {"5minute": 5, "15minute": 15, "30minute": 30, "60minute": 60, "day": 1440}[interval]
        if interval == "day":
            # Daily bars skip weekends/holidays; over-fetch calendar days to retain ``count`` bars.
            start_local = end_local - timedelta(days=max(30, count * 3))
        else:
            start_local = end_local - timedelta(minutes=minutes_per * count)

        data = self.client.historical_data(
            instrument_token=instrument_token,
            from_date=start_local,
            to_date=end_local,
            interval=interval,
            continuous=False,
            oi=False,
        )
        return self._closed_rows(data, minutes_per, now)[-count:]

    def _fetch_1m_session(self, symbol: str, now: datetime) -> list[dict]:
        """All closed 1m bars from today's NSE session open (09:15 IST) through ``now``."""
        instrument_token = self.instrument_tokens[symbol]
        end_local = now.astimezone(self.exchange_tz).replace(second=0, microsecond=0)
        session_open = datetime.combine(end_local.date(), time(9, 15), tzinfo=self.exchange_tz)
        start_local = session_open
        if end_local < session_open:
            start_local = session_open - timedelta(days=1)
        data = self.client.historical_data(
            instrument_token=instrument_token,
            from_date=start_local,
            to_date=end_local,
            interval="minute",
            continuous=False,
            oi=False,
        )
        return self._closed_rows(data, 1, now)

    def _fetch_session_hourlies(self, symbol: str, now: datetime, calendar_days: int = 120) -> list[dict]:
        instrument_token = self.instrument_tokens[symbol]
        end_local = now.astimezone(self.exchange_tz).replace(second=0, microsecond=0)
        start_local = end_local - timedelta(days=calendar_days)
        data = self.client.historical_data(
            instrument_token=instrument_token,
            from_date=start_local,
            to_date=end_local,
            interval="60minute",
            continuous=False,
            oi=False,
        )
        return self._closed_rows(data, 60, now)

    def _fetch_session_5m(self, symbol: str, now: datetime, calendar_days: int = 45) -> list[dict]:
        instrument_token = self.instrument_tokens[symbol]
        end_local = now.astimezone(self.exchange_tz).replace(second=0, microsecond=0)
        start_local = end_local - timedelta(days=calendar_days)
        data = self.client.historical_data(
            instrument_token=instrument_token,
            from_date=start_local,
            to_date=end_local,
            interval="5minute",
            continuous=False,
            oi=False,
        )
        return self._closed_rows(data, 5, now)

    def _closed_rows(self, rows: list[dict], step_minutes: int, now: datetime) -> list[dict]:
        """Discard the exchange's currently forming bar from signal calculations."""
        cutoff = now.astimezone(self.exchange_tz)
        closed: list[dict] = []
        for row in rows:
            opened = row["date"]
            if opened.tzinfo is None:
                opened = opened.replace(tzinfo=self.exchange_tz)
            if opened + timedelta(minutes=step_minutes) <= cutoff:
                closed.append(row)
        return closed

    def _to_candle(self, symbol: str, timeframe: str, row: dict) -> CandleDTO:
        open_time_local = row["date"]
        if open_time_local.tzinfo is None:
            open_time_local = open_time_local.replace(tzinfo=self.exchange_tz)
        open_time_utc = open_time_local.astimezone(timezone.utc)
        step = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "1d": 1440}[timeframe]
        close_time_utc = open_time_utc + timedelta(minutes=step)
        return CandleDTO(
            symbol=symbol,
            timeframe=timeframe,
            open_time=open_time_utc,
            close_time=close_time_utc,
            open=float(row["open"]),
            high=float(row["high"]),
            low=float(row["low"]),
            close=float(row["close"]),
            volume=float(row["volume"]),
            is_closed=True,
        )

    def _aggregate_to_4h(
        self,
        symbol: str,
        hourly_rows: list[dict],
        count: int,
        now: datetime,
        *,
        market: str = "NSE",
    ) -> list[CandleDTO]:
        if (market or "").strip().upper() == "MCX":
            return aggregate_mcx_session_4h(
                symbol,
                hourly_rows,
                count,
                app_timezone=str(self.exchange_tz.key),
                now=now,
            )
        return aggregate_nse_session_4h(
            symbol,
            hourly_rows,
            count,
            app_timezone=str(self.exchange_tz.key),
            now=now,
        )

    def _aggregate_to_2h(
        self,
        symbol: str,
        hourly_rows: list[dict],
        count: int,
        now: datetime,
        *,
        market: str = "NSE",
    ) -> list[CandleDTO]:
        if (market or "").strip().upper() == "MCX":
            return aggregate_mcx_session_2h(
                symbol,
                hourly_rows,
                count,
                app_timezone=str(self.exchange_tz.key),
                now=now,
            )
        return aggregate_nse_session_2h(
            symbol,
            hourly_rows,
            count,
            app_timezone=str(self.exchange_tz.key),
            now=now,
        )

    def _aggregate_to_10m(
        self,
        symbol: str,
        five_minute_rows: list[dict],
        count: int,
        now: datetime,
        *,
        market: str = "NSE",
    ) -> list[CandleDTO]:
        if (market or "").strip().upper() == "MCX":
            return aggregate_mcx_session_10m(
                symbol,
                five_minute_rows,
                count,
                app_timezone=str(self.exchange_tz.key),
                now=now,
            )
        return aggregate_nse_session_10m(
            symbol,
            five_minute_rows,
            count,
            app_timezone=str(self.exchange_tz.key),
            now=now,
        )
