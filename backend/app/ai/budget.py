"""AI call budget (architecture §7.3, TI-10): calls per turn and the background lane."""

import logging
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager

from app.ai.gateway import AIBudgetExceeded

log = logging.getLogger(__name__)

BACKGROUND = "background"


class Budget:
    """Every gateway call takes a slot. Background calls run only when enabled and no
    foreground call is in flight (FP-112: foreground first); callers skip the optional step on
    `AIBudgetExceeded`. Per-provider concurrency is the gateway's `max_concurrency`."""

    def __init__(self, max_calls_per_turn: int, background_enabled: bool):
        self.max_calls_per_turn = max_calls_per_turn
        self.background_enabled = background_enabled
        self._calls: Counter[str] = Counter()
        self._foreground = 0

    def _refuse(self, purpose: str, turn_id: str | None, reason: str) -> AIBudgetExceeded:
        log.warning(
            "ai_budget_exceeded", extra={"purpose": purpose, "turn_id": turn_id, "reason": reason}
        )
        return AIBudgetExceeded(f"{purpose}: {reason}")

    @contextmanager
    def slot(self, purpose: str, turn_id: str | None) -> Iterator[None]:
        background = purpose == BACKGROUND
        if background and not self.background_enabled:
            raise self._refuse(purpose, turn_id, "background prompts are disabled")
        if background and self._foreground:
            raise self._refuse(purpose, turn_id, "foreground call in flight")
        if turn_id is not None:
            if self._calls[turn_id] >= self.max_calls_per_turn:
                raise self._refuse(purpose, turn_id, f"{self.max_calls_per_turn} calls per turn")
            self._calls[turn_id] += 1
        self._foreground += not background
        try:
            yield
        finally:
            self._foreground -= not background

    def end_turn(self, turn_id: str) -> None:
        self._calls.pop(turn_id, None)
