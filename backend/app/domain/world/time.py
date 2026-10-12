"""Game time (FP-069, TI-15): a calendar day index plus the minute of that day.

Legacy stored "now" as `{dayIndex, timeMinutes}` and every other timestamp as an absolute
world minute (`dayIndex * 1440 + minute`). Here every game timestamp is a `GameTime`;
`total_minutes` is the absolute value used for arithmetic.
"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.errors import RuleViolation

MINUTES_PER_DAY = 1440


class GameTime(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    day_index: int = Field(0, ge=0)
    minute: int = Field(0, ge=0, lt=MINUTES_PER_DAY)

    @classmethod
    def from_total_minutes(cls, total: int) -> "GameTime":
        day, minute = divmod(total, MINUTES_PER_DAY)
        return cls(day_index=day, minute=minute)

    @property
    def total_minutes(self) -> int:
        return self.day_index * MINUTES_PER_DAY + self.minute

    def plus(self, minutes: int) -> "GameTime":
        """Time only moves forward (FP-069)."""
        if minutes < 0:
            raise RuleViolation("time_backwards", f"elapsed minutes must be >= 0, got {minutes}")
        return GameTime.from_total_minutes(self.total_minutes + minutes)
