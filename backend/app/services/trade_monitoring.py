"""Milestone 3 — Trade monitoring references closed-bar exit evaluation."""

from .order_execution.exit_engine import ExitDecision, evaluate_exit_version1

__all__ = ["evaluate_exit_version1", "ExitDecision"]
