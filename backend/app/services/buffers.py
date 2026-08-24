from __future__ import annotations

from collections import defaultdict, deque
import threading

from ..models import Candle


class CandleBufferManager:
    def __init__(self, maxlen: int = 100) -> None:
        self.maxlen = maxlen
        self._buffers = defaultdict(lambda: deque(maxlen=self.maxlen))
        self._lock = threading.Lock()

    def push_many(self, symbol: str, timeframe: str, candles: list[Candle]) -> None:
        key = f"{symbol}:{timeframe}"
        with self._lock:
            dq = self._buffers[key]
            dq.clear()
            for candle in candles[-self.maxlen :]:
                dq.append(candle)

    def get(self, symbol: str, timeframe: str) -> list[Candle]:
        with self._lock:
            return list(self._buffers[f"{symbol}:{timeframe}"])
