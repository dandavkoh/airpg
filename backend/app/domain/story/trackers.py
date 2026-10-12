"""Trackers: counters the story keeps visible (legacy `Tracker.js`, part of FP-091/093
story tooling).

Legacy stored every value as display text ("0/3", "1 hour, 18 minutes"). Here the value
is typed per kind; the display text is built by the frontend (TI-15).
"""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, model_validator

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id
from app.domain.world.time import GameTime


class TrackerKind(StrEnum):
    COUNTDOWN = "countdown"
    COUNT = "count"
    PROGRESS = "progress"  # x out of total
    PERCENTAGE = "percentage"
    TEXT = "text"


class Tracker(BaseModel):
    id: Id
    name: Name
    kind: TrackerKind
    description: Text = ""
    note: Text = ""
    hidden_from_player: bool = False
    updated: GameTime
    value: float | None = None  # count, progress (current), percentage
    total: float | None = None  # progress only
    text: Label | None = None  # text only
    until: GameTime | None = None  # countdown only

    @model_validator(mode="after")
    def _value_matches_kind(self) -> Self:
        needed = {
            TrackerKind.COUNTDOWN: {"until"},
            TrackerKind.COUNT: {"value"},
            TrackerKind.PROGRESS: {"value", "total"},
            TrackerKind.PERCENTAGE: {"value"},
            TrackerKind.TEXT: {"text"},
        }[self.kind]
        present = {f for f in ("value", "total", "text", "until") if getattr(self, f) is not None}
        if present != needed:
            raise ValueError(f"tracker {self.id}: {self.kind} needs exactly {sorted(needed)}")
        return self
