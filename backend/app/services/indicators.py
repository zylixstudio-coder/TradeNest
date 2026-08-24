from __future__ import annotations

from dataclasses import dataclass

# Minimum 4h bars for Tenkan/Kijun plus displaced Senkou A/B (52-bar span anchored 26 bars back).
ICHIMOKU_MIN_BARS = 78


@dataclass
class IchimokuSnapshot:
    tenkan: float
    kijun: float
    senkou_a: float
    senkou_b: float


def atr(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> float:
    if len(highs) < period + 1 or len(lows) < period + 1 or len(closes) < period + 1:
        raise ValueError("Not enough candles for ATR.")
    true_ranges: list[float] = []
    for i in range(1, len(highs)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        true_ranges.append(tr)
    return sum(true_ranges[-period:]) / period


def vwap(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
    *,
    window: int = 0,
) -> float:
    if not (len(highs) == len(lows) == len(closes) == len(volumes)):
        raise ValueError("OHLC and volume series must have the same length.")
    if not closes:
        raise ValueError("Not enough candles for VWAP.")
    if window > 0:
        if len(closes) < window:
            raise ValueError(f"Need at least {window} candles for VWAP.")
        highs = highs[-window:]
        lows = lows[-window:]
        closes = closes[-window:]
        volumes = volumes[-window:]

    total_volume = sum(float(v) for v in volumes)
    if total_volume <= 0:
        raise ValueError("VWAP requires positive volume.")

    weighted_price = 0.0
    for high, low, close, volume in zip(highs, lows, closes, volumes):
        typical_price = (float(high) + float(low) + float(close)) / 3.0
        weighted_price += typical_price * float(volume)
    return weighted_price / total_volume


def rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        raise ValueError("Not enough candles for RSI.")
    gains: list[float] = []
    losses: list[float] = []
    for i in range(len(closes) - period, len(closes)):
        delta = closes[i] - closes[i - 1]
        if delta >= 0:
            gains.append(delta)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-delta)
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def bollinger_bands(
    closes: list[float],
    *,
    period: int = 20,
    std_dev: float = 2.0,
) -> tuple[float, float, float]:
    if len(closes) < period:
        raise ValueError("Not enough candles for Bollinger bands.")
    window = closes[-period:]
    middle = sum(window) / period
    variance = sum((x - middle) ** 2 for x in window) / period
    band = std_dev * (variance**0.5)
    return middle - band, middle, middle + band


def atr_expansion_vs_recent_mean(
    highs: list[float],
    lows: list[float],
    closes: list[float],
    *,
    period: int = 14,
    mean_window: int = 20,
) -> tuple[bool, float, float, str]:
    """
    Version 1 §4 — ATR expansion (>= average of recent ATR).

    Compares the ATR ending on the latest closed bar to the mean of the prior
    ``mean_window - 1`` ATR values in the same rolling series (each step = one 5m bar).
    Default window 13 → baseline spans ~12 × 5m ≈ 1 hour.
    """
    n = len(closes)
    min_needed = period + mean_window
    if n < min_needed:
        return False, 0.0, 0.0, f"need at least {min_needed} closes"

    atr_values: list[float] = []
    for end in range(period + 1, n + 1):
        atr_values.append(atr(highs[:end], lows[:end], closes[:end], period))

    tail = atr_values[-mean_window:]
    current = tail[-1]
    baseline = sum(tail[:-1]) / (len(tail) - 1)
    ok = current >= baseline
    return ok, current, baseline, "atr>=mean(recent_prior)"


def ichimoku(highs: list[float], lows: list[float]) -> IchimokuSnapshot:
    """
    Ichimoku components aligned with common platforms (e.g. TradingView):

    - **Tenkan / Kijun** — computed on the **latest** closed bar (9- and 26-period midpoints).
    - **Senkou A / B** — **Leading spans under the latest bar**: values are taken from the bar
      **26 periods earlier**, then plotted forward 26 bars (standard displacement). Comparing
      *today's close* to *today's cloud edge* uses those displaced spans — not
      (Tenkan_now + Kijun_now) / 2.

    Requires **ICHIMOKU_MIN_BARS** candles on this timeframe: Senkou B needs a 52-period window
    ending at ref, with ref = last_index - 26 and ref >= 51.
    """
    if len(highs) != len(lows):
        raise ValueError("highs and lows must have the same length.")
    n = len(highs)
    if n < ICHIMOKU_MIN_BARS:
        raise ValueError(
            f"Not enough candles for Ichimoku cloud displacement ({ICHIMOKU_MIN_BARS} bars required; "
            "52-period span B anchored 26 bars before the latest close)."
        )

    last_i = n - 1
    ref = last_i - 26
    # Tenkan / Kijun on latest bar (conversion & base lines traders see "now").
    tenkan_now = (max(highs[last_i - 8 : last_i + 1]) + min(lows[last_i - 8 : last_i + 1])) / 2
    kijun_now = (max(highs[last_i - 25 : last_i + 1]) + min(lows[last_i - 25 : last_i + 1])) / 2

    tenkan_ref = (max(highs[ref - 8 : ref + 1]) + min(lows[ref - 8 : ref + 1])) / 2
    kijun_ref = (max(highs[ref - 25 : ref + 1]) + min(lows[ref - 25 : ref + 1])) / 2
    senkou_a = (tenkan_ref + kijun_ref) / 2
    senkou_b = (max(highs[ref - 51 : ref + 1]) + min(lows[ref - 51 : ref + 1])) / 2

    return IchimokuSnapshot(tenkan=tenkan_now, kijun=kijun_now, senkou_a=senkou_a, senkou_b=senkou_b)
