"""Strict cycle bookend FSM (IDLE ↔ REGIME_UPDATE) when enabled."""

from __future__ import annotations

import logging

logger = logging.getLogger("trading_bot")


class CycleBookendFsm:
    """
    Optional deterministic bookends per regime cycle.

    When ``strict`` is false, methods are no-ops.
    When ``strict`` is true, each cycle must start from ``IDLE`` and end in ``REGIME_UPDATE``
    before returning to ``IDLE``.
    """

    __slots__ = ("strict", "phase")

    def __init__(self, *, strict: bool) -> None:
        self.strict = bool(strict)
        self.phase = "IDLE"

    def begin_regime_cycle(self) -> None:
        if not self.strict:
            return
        if self.phase != "IDLE":
            logger.warning(
                "CYCLE_FSM_VIOLATION expected IDLE before cycle start, got %s — resetting to IDLE",
                self.phase,
            )
            self.phase = "IDLE"
        self.phase = "REGIME_UPDATE"

    def end_regime_cycle(self) -> None:
        if not self.strict:
            self.phase = "IDLE"
            return
        if self.phase != "REGIME_UPDATE":
            logger.warning(
                "CYCLE_FSM_VIOLATION expected REGIME_UPDATE before cycle end, got %s — forcing IDLE",
                self.phase,
            )
        self.phase = "IDLE"
