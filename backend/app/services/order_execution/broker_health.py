"""Version 1 §11 — consecutive broker/API failures gate new entries until reconcile succeeds."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BrokerHealthTracker:
    """Freeze new Milestone 2 entries after repeated API failures (positions/quotes/orders)."""

    freeze_after_failures: int = 3
    consecutive_failures: int = 0

    def reset(self) -> None:
        self.consecutive_failures = 0

    def success(self) -> None:
        self.consecutive_failures = 0

    def failure(self) -> None:
        self.consecutive_failures += 1

    @property
    def frozen(self) -> bool:
        return self.consecutive_failures >= max(1, self.freeze_after_failures)
