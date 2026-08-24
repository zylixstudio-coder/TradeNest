from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class CandleDTO:
    symbol: str
    timeframe: str
    open_time: datetime
    close_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_closed: bool = True
