"""Time of day and calendar date (FP-069, FP-070 basics). Source: `Globals.js`
`getCalendarDate`, `getTimeSegment`, `getLightLevelDescription`, config `time.segmentBoundaries`.

Everything is an index: names and texts are world data the client formats (F-04). Day 0 is the
first day of the first month of year 1, on the first weekday, like legacy.
"""

from enum import StrEnum

from pydantic import BaseModel

from app.domain.world.calendar import Calendar
from app.domain.world.time import GameTime


class Segment(StrEnum):
    DAWN = "dawn"
    DAY = "day"
    DUSK = "dusk"
    NIGHT = "night"


# Legacy `config.default.yaml` `time.segmentBoundaries` (start minute of each segment).
SEGMENT_STARTS = {Segment.DAWN: 360, Segment.DAY: 480, Segment.DUSK: 1080, Segment.NIGHT: 1200}


class CalendarDate(BaseModel):
    year: int  # 1-based
    month: int  # index into Calendar.months
    day: int  # 1-based day of the month
    weekday: int  # index into Calendar.weekdays
    season: int  # index into Calendar.seasons
    holiday: int | None = None  # index into Calendar.holidays


class Clock(BaseModel):
    time: GameTime
    segment: Segment
    date: CalendarDate
    lighting: str | None  # the season's time description (world data), if it has one


def segment_of(minute: int) -> Segment:
    """The last segment that started at or before `minute` (before dawn it is still night)."""
    started = [s for s, start in SEGMENT_STARTS.items() if minute >= start]
    return started[-1] if started else Segment.NIGHT


def date_of(calendar: Calendar, time: GameTime) -> CalendarDate:
    year_days = sum(m.days for m in calendar.months)
    year, day_of_year = divmod(time.day_index, year_days)
    month = 0
    while day_of_year >= calendar.months[month].days:
        day_of_year -= calendar.months[month].days
        month += 1
    day = day_of_year + 1
    holiday = next(
        (i for i, h in enumerate(calendar.holidays) if (h.month, h.day) == (month, day)), None
    )
    return CalendarDate(
        year=year + 1,
        month=month,
        day=day,
        weekday=time.day_index % len(calendar.weekdays),
        season=calendar.months[month].season,
        holiday=holiday,
    )


def clock(calendar: Calendar, time: GameTime) -> Clock:
    date = date_of(calendar, time)
    entries = sorted(calendar.seasons[date.season].time_descriptions, key=lambda t: t.minute)
    lighting = next((t.description for t in reversed(entries) if time.minute >= t.minute), None)
    if lighting is None and entries:
        lighting = entries[0].description  # legacy: before the first entry, the first one
    return Clock(time=time, segment=segment_of(time.minute), date=date, lighting=lighting)
