"""Entry signals, risk, ledger, and broker order execution."""

from .signal_engine import TradeSignalEvaluation, evaluate_trade_signal
from .version1_spec import Version1TradingParams

# Backward-compatible aliases (deprecated)
Milestone2Evaluation = TradeSignalEvaluation
evaluate_milestone2_signal = evaluate_trade_signal

__all__ = [
    "Version1TradingParams",
    "TradeSignalEvaluation",
    "evaluate_trade_signal",
    "Milestone2Evaluation",
    "evaluate_milestone2_signal",
]
