"""Calendar segments (FP-070) and regional weather (FP-071) with the legacy scenarios TIME-1
(multi-hour rest) and TIME-3 (season boundary), `legacy/tests/followup_api_playtest/
scenarios/long-time/`."""

from collections import Counter

import pytest

from app.domain.characters.needs import default_need_bars, init_need_bars
from app.domain.characters.status_effects import StatusEffect
from app.domain.commands import AddRegion, AdvanceTime, apply
from app.domain.content import default_calendar
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.world.calendar import DaySegments
from app.domain.world.clock import clock, segment_of
from app.domain.world.location import GenerationHints, WeatherExposure
from app.domain.world.region import Region, SeasonWeather, Weather, WeatherState, WeatherType
from app.domain.world.time import GameTime
from app.domain.world.weather import local_weather, roll_weather, update_weather
from tests.factories import small_state

RULES = CampaignRules()


def _weather() -> Weather:
    return Weather(
        seasons=[
            SeasonWeather(
                season="Winter",
                weather_types=[
                    WeatherType(name="Snow", relative_frequency=3, min_minutes=60, max_minutes=120),
                    WeatherType(name="Sleet", relative_frequency=1, min_minutes=30, max_minutes=30),
                ],
            ),
            SeasonWeather(
                season="Spring",
                weather_types=[
                    WeatherType(name="Drizzle", min_minutes=240, max_minutes=240),
                ],
            ),
        ]
    )


def _state(time: GameTime) -> GameState:
    """small_state with the Gregorian calendar and weather in the village region."""
    state = small_state()
    state.calendar = default_calendar()
    state.time = time
    state.regions["village"].weather = _weather()
    state.regions["cellars"].weather = Weather(dynamic=False)
    return state


@pytest.mark.feature("FP-070")
def test_day_segments_are_configurable_per_calendar() -> None:
    late = DaySegments(dawn=420, day=540, dusk=1140, night=1260)
    assert segment_of(400) == "dawn"
    assert segment_of(400, late) == "night"
    calendar = default_calendar().model_copy(update={"segments": late})
    assert clock(calendar, GameTime(minute=1200)).segment == "dusk"
    with pytest.raises(ValueError, match="order"):
        DaySegments(dawn=500, day=480)


@pytest.mark.feature("FP-071")
def test_weather_is_weighted_by_frequency_and_reproducible_per_seed() -> None:
    weather, now = _weather(), GameTime()
    first = [roll_weather(weather, "Winter", now, Rng.from_seed(7)) for _ in range(3)]
    assert len({w.model_dump_json() for w in first}) == 1  # same seed, same weather
    rng = Rng.from_seed(1)
    counts = Counter(roll_weather(weather, "Winter", now, rng).name for _ in range(4000))
    assert 0.70 < counts["Snow"] / 4000 < 0.80  # 3 : 1
    snow = roll_weather(weather, "Winter", GameTime(day_index=1), Rng.from_seed(3))
    assert snow.next_change_minutes == 1440 + snow.duration_minutes


@pytest.mark.feature("FP-071")
def test_an_unknown_season_uses_the_first_entry_like_legacy() -> None:
    assert roll_weather(_weather(), "Summer", GameTime(), Rng.from_seed(1)).season == "Winter"


@pytest.mark.feature("FP-071")
def test_weather_holds_until_it_runs_out_then_changes() -> None:
    state = _state(GameTime(day_index=10))  # January: winter
    update_weather(state.regions, state.calendar, state.time, state.rng)
    current = state.regions["village"].weather_state
    assert current is not None and current.season == "Winter"
    rng_before = state.rng.state
    almost = current.next_change_minutes - state.time.total_minutes - 1
    apply(state, AdvanceTime(minutes=almost), RULES)
    assert state.regions["village"].weather_state == current
    assert state.rng.state == rng_before  # nothing rolled
    apply(state, AdvanceTime(minutes=1), RULES)
    assert state.regions["village"].weather_state != current


@pytest.mark.feature("FP-071")
def test_time3_crossing_into_spring_recomputes_the_weather_exactly_once() -> None:
    """TIME-3: Feb 28 23:58 (+5 min) → Mar 1 00:03, spring; one deterministic recomputation."""
    state = _state(GameTime.from_total_minutes(84958))
    winter = WeatherState(
        season="Winter",
        name="Snow",
        duration_minutes=600,
        next_change_minutes=84958 + 600,
    )
    state.regions["village"].weather_state = winter
    before = clock(state.calendar, state.time)
    assert state.calendar.seasons[before.date.season].name == "Winter"
    apply(state, AdvanceTime(minutes=5), RULES)
    after = clock(state.calendar, state.time)
    assert (state.time.day_index, state.time.minute) == (59, 3)
    assert (state.calendar.months[after.date.month].name, after.date.day) == ("March", 1)
    assert state.calendar.seasons[after.date.season].name == "Spring"
    spring = state.regions["village"].weather_state
    assert spring is not None
    assert (spring.season, spring.name, spring.next_change_minutes) == (
        "Spring",
        "Drizzle",
        84963 + 240,
    )
    rng_after = state.rng.state
    apply(state, AdvanceTime(minutes=5), RULES)
    assert state.regions["village"].weather_state == spring  # no second recomputation
    assert state.rng.state == rng_after
    replay = _state(GameTime.from_total_minutes(84958))
    replay.regions["village"].weather_state = winter
    apply(replay, AdvanceTime(minutes=5), RULES)
    assert replay.regions["village"].weather_state == spring  # deterministic


@pytest.mark.feature("FP-071")
def test_child_regions_inherit_and_indoor_locations_have_no_weather() -> None:
    state = _state(GameTime(day_index=3))
    update_weather(state.regions, state.calendar, state.time, state.rng)
    assert state.regions["cellars"].weather_state is None  # no own weather, no roll
    cellar = state.locations["cellar"]
    inherited = local_weather(state.regions, cellar)
    assert inherited.region_id == "village"
    assert inherited.weather == state.regions["village"].weather_state
    assert inherited.exposure is WeatherExposure.EXPOSED  # default like legacy
    cellar.generation_hints = GenerationHints(weather=WeatherExposure.NONE)
    assert local_weather(state.regions, cellar).weather is None
    cellar.generation_hints = GenerationHints(weather=WeatherExposure.SHELTERED)
    assert local_weather(state.regions, cellar).weather is not None
    state.regions["village"].weather = Weather(dynamic=False)
    assert local_weather(state.regions, state.locations["square"]).weather is None


@pytest.mark.feature("FP-071")
def test_a_new_region_rolls_its_first_weather() -> None:
    state = _state(GameTime(day_index=100))  # April: spring
    apply(state, AddRegion(region=Region(id="moor", name="Moor", weather=_weather())), RULES)
    rolled = state.regions["moor"].weather_state
    assert rolled is not None and rolled.name == "Drizzle"
    apply(state, AddRegion(region=Region(id="hall", name="Hall")), RULES)
    assert state.regions["hall"].weather_state is None  # no weather definition


@pytest.mark.feature("FP-069")
@pytest.mark.feature("FP-071")
def test_time1_eight_hours_of_sleep_in_one_step() -> None:
    """TIME-1 (reduced to the time mechanics; rest recovery is the AI's `heal` proposal):
    exact time and labels after 480 minutes, a timed status expires, need bars tick once
    for the whole span, weather is recomputed at the end only."""
    state = _state(GameTime(day_index=0, minute=22 * 60))  # Jan 1, 22:00
    hero = state.actors["hero"]
    hero.status_effects = [
        StatusEffect(id="tonic", name="Tonic", description="Warm.", remaining_minutes=10)
    ]
    hero.need_bars = {}
    init_need_bars(hero, default_need_bars())
    food_before = hero.need_bars["food"]
    apply(state, AdvanceTime(minutes=480), RULES)
    after = clock(state.calendar, state.time)
    assert (state.time.day_index, state.time.minute, after.segment) == (1, 360, "dawn")
    assert (after.date.month, after.date.day) == (0, 2)
    assert state.calendar.weekdays[after.date.weekday] == "Monday"
    assert hero.status_effects == []
    assert hero.need_bars["food"] < food_before
    weather = state.regions["village"].weather_state
    assert weather is not None and weather.next_change_minutes > state.time.total_minutes
