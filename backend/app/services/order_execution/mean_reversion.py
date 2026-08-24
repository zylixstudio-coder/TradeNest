"""Range-day mean reversion entries: Bollinger band touch + RSI extreme (strategy doc §B2)."""

from __future__ import annotations

from dataclasses import dataclass

from ..indicators import bollinger_bands, rsi
from .strategy_params import StrategyParams


@dataclass(frozen=True)
class MeanReversionSignal:
    passed: bool
    side: str | None
    detail: str


def evaluate_mean_reversion_signal(
    closes: list[float],
    *,
    params: StrategyParams,
) -> MeanReversionSignal:
    period = params.mean_reversion_bb_period
    rsi_period = params.mean_reversion_rsi_period
    min_len = max(period, rsi_period + 1)
    if len(closes) < min_len:
        return MeanReversionSignal(
            passed=False,
            side=None,
            detail=f"need ≥{min_len} closes, have {len(closes)}",
        )

    lower, mid, upper = bollinger_bands(
        closes,
        period=period,
        std_dev=params.mean_reversion_bb_std,
    )
    rsi_now = rsi(closes, period=rsi_period)
    close_now = float(closes[-1])

    if close_now <= lower and rsi_now <= params.mean_reversion_rsi_oversold:
        return MeanReversionSignal(
            passed=True,
            side="LONG",
            detail=(
                f"bb_touch_lower close={close_now:.2f} lower={lower:.2f} "
                f"rsi={rsi_now:.1f}≤{params.mean_reversion_rsi_oversold}"
            ),
        )

    if close_now >= upper and rsi_now >= params.mean_reversion_rsi_overbought:
        return MeanReversionSignal(
            passed=True,
            side="SHORT",
            detail=(
                f"bb_touch_upper close={close_now:.2f} upper={upper:.2f} "
                f"rsi={rsi_now:.1f}≥{params.mean_reversion_rsi_overbought}"
            ),
        )

    return MeanReversionSignal(
        passed=False,
        side=None,
        detail=(
            f"no_setup close={close_now:.2f} bb=[{lower:.2f},{mid:.2f},{upper:.2f}] "
            f"rsi={rsi_now:.1f}"
        ),
    )
