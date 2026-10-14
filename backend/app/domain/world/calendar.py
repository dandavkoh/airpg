"""Calendar (FP-070). Source: `calendarDefinition.json`, `Globals.js` calendar helpers.

Names are world data in the campaign language; every cross-reference is an index (legacy
referenced months and seasons by name). Date arithmetic: `app/domain/world/clock.py`.
"""

from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.domain.fields import Label, Minutes, Name, Text
from app.domain.world.time import MINUTES_PER_DAY


class Month(BaseModel):
    name: Name
    days: int = Field(ge=1)
    season: int = Field(ge=0)  # index into Calendar.seasons


class TimeOfDayDescription(BaseModel):
    minute: int = Field(ge=0, lt=MINUTES_PER_DAY)
    description: Text


class Season(BaseModel):
    name: Name
    description: Text = ""
    start_month: int = Field(ge=0)  # index into Calendar.months
    start_day: int = Field(ge=1)
    day_length_minutes: Minutes = 0
    time_descriptions: list[TimeOfDayDescription] = []
    # for place pictures only (FP-130), legacy vegetationDescription / interiorDescription
    vegetation: Text = ""
    interior: Text = ""


class Holiday(BaseModel):
    name: Name
    description: Text = ""
    month: int = Field(ge=0)
    day: int = Field(ge=1)


class DaySegments(BaseModel):
    """Start minute of each time-of-day segment (legacy config `time.segmentBoundaries`)."""

    dawn: int = Field(360, ge=0, lt=MINUTES_PER_DAY)
    day: int = Field(480, ge=0, lt=MINUTES_PER_DAY)
    dusk: int = Field(1080, ge=0, lt=MINUTES_PER_DAY)
    night: int = Field(1200, ge=0, lt=MINUTES_PER_DAY)

    @model_validator(mode="after")
    def _ascending(self) -> Self:
        if not self.dawn < self.day < self.dusk < self.night:
            raise ValueError("segments must start in the order dawn < day < dusk < night")
        return self


class Calendar(BaseModel):
    year_name: Label = ""
    months: list[Month] = Field(min_length=1)
    weekdays: list[Name] = Field(min_length=1)
    seasons: list[Season] = Field(min_length=1)
    holidays: list[Holiday] = []
    segments: DaySegments = DaySegments()

    @model_validator(mode="after")
    def _references_exist(self) -> Self:
        for month in self.months:
            if month.season >= len(self.seasons):
                raise ValueError(f"month {month.name!r} refers to unknown season {month.season}")
        dated = [(s.name, s.start_month, s.start_day) for s in self.seasons]
        dated += [(h.name, h.month, h.day) for h in self.holidays]
        for name, index, day in dated:
            if index >= len(self.months) or day > self.months[index].days:
                raise ValueError(f"{name!r} refers to a day that does not exist")
        return self
