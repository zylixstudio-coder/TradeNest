from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ..dto import CandleDTO


class CandleDataProvider(Protocol):
    def fetch_closed_candles(
        self, symbol: str, timeframe: str, count: int, now: datetime
    ) -> list[CandleDTO]:
        ...
