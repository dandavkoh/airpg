"""Time of day and date (FP-069) with the legacy scenario TIME-2 (midnight)."""

import pytest

from app.domain.content import start_profiles
from app.domain.world.clock import Segment, clock, segment_of
from app.domain.world.time import GameTime

CALENDAR = start_profiles()["frontier-fantasy"].calendar


@pytest.mark.feature("FP-069")
@pytest.mark.parametrize(
    ("minute", "segment"),
    [
        (0, "night"),
        (359, "night"),
        (360, "dawn"),
        (480, "day"),
        (1079, "day"),
        (1080, "dusk"),
        (1200, "night"),
        (1439, "night"),
    ],
)
def test_segments_follow_the_legacy_boundaries(minute: int, segment: str) -> None:
    assert segment_of(minute) == Segment(segment)


@pytest.mark.feature("FP-069")
def test_time2_crossing_midnight_changes_day_date_weekday_and_lighting() -> None:
    """TIME-2: 11:03 + 775 min = 23:58 on Sunday, January 1, year 1; +5 min = 00:03 Monday,
    January 2; segment night on both sides; winter lighting texts from the calendar."""
    start = GameTime(day_index=0, minute=663)
    before = clock(CALENDAR, start.plus(775))
    after = clock(CALENDAR, start.plus(780))
    assert (before.time.day_index, before.time.minute, before.segment) == (0, 1438, "night")
    assert (before.date.year, before.date.month, before.date.day, before.date.weekday) == (
        1,
        0,
        1,
        0,
    )
    assert CALENDAR.weekdays[before.date.weekday] == "Sunday"
    assert before.lighting == "Night returns with poor visibility."
    assert (after.time.day_index, after.time.minute, after.segment) == (1, 3, "night")
    assert (after.date.month, after.date.day, CALENDAR.weekdays[after.date.weekday]) == (
        0,
        2,
        "Monday",
    )
    assert after.lighting == "Deep night with minimal natural light."
    assert CALENDAR.seasons[after.date.season].name == "Winter"


@pytest.mark.feature("FP-069")
def test_month_and_year_boundaries() -> None:
    assert clock(CALENDAR, GameTime(day_index=31)).date.model_dump(exclude={"holiday"}) == {
        "year": 1,
        "month": 1,
        "day": 1,
        "weekday": 3,
        "season": 0,
    }
    new_year = clock(CALENDAR, GameTime(day_index=365)).date
    assert (new_year.year, new_year.month, new_year.day) == (2, 0, 1)
    spring = clock(CALENDAR, GameTime(day_index=59)).date  # March 1
    assert CALENDAR.seasons[spring.season].name == "Spring"


@pytest.mark.feature("FP-069")
def test_holidays_are_found_by_month_and_day() -> None:
    new_year = clock(CALENDAR, GameTime(day_index=0)).date
    assert new_year.holiday is not None
    assert CALENDAR.holidays[new_year.holiday].name == "New Year's Day"
    assert clock(CALENDAR, GameTime(day_index=1)).date.holiday is None
