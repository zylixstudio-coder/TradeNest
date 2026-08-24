import pytest

from app.services.indicators import atr, atr_expansion_vs_recent_mean, ichimoku


def test_atr_returns_positive_value():
    highs = [10 + i * 0.3 for i in range(20)]
    lows = [9 + i * 0.3 for i in range(20)]
    closes = [9.5 + i * 0.3 for i in range(20)]
    result = atr(highs, lows, closes, period=14)
    assert result > 0


def test_atr_expansion_requires_minimum_length():
    highs = [100 + i for i in range(20)]
    lows = [99 + i for i in range(20)]
    closes = [99.5 + i for i in range(20)]
    ok, _, _, msg = atr_expansion_vs_recent_mean(highs, lows, closes, period=14, mean_window=20)
    assert ok is False
    assert "need" in msg


def test_atr_expansion_smoke_with_enough_bars():
    n = 45
    highs = [100 + i * 0.2 for i in range(n)]
    lows = [99 + i * 0.2 for i in range(n)]
    closes = [99.5 + i * 0.2 for i in range(n)]
    ok, cur, base, _msg = atr_expansion_vs_recent_mean(highs, lows, closes, period=14, mean_window=20)
    assert isinstance(ok, bool)
    assert cur > 0 and base > 0


def test_ichimoku_requires_minimum_bars():
    highs = [100 + i for i in range(50)]
    lows = [99 + i for i in range(50)]
    with pytest.raises(ValueError, match="78"):
        ichimoku(highs, lows)


def test_ichimoku_has_all_components():
    # Need ≥78 bars for displaced Senkou spans under latest close.
    highs = [100 + i * 0.4 for i in range(80)]
    lows = [95 + i * 0.2 for i in range(80)]
    snapshot = ichimoku(highs, lows)
    assert snapshot.tenkan > 0
    assert snapshot.kijun > 0
    assert snapshot.senkou_a > 0
    assert snapshot.senkou_b > 0
