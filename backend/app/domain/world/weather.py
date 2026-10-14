"""Regional weather (FP-071). Source: `Region.js` `resolveCurrentWeather`,
`#pickWeatherTypeForSeason`, `LocationWeatherExposure.js`.

A region with its own dynamic weather keeps a `WeatherState` until it runs out or the season
changes; then it rolls a new one (weighted by relative frequency, duration within the type's
range) with the campaign RNG. Legacy rolled lazily while reading, with `Math.random`; here the
roll happens when time advances (`update_weather`), so reads never change the state and a
seed reproduces the weather. A region without its own weather inherits its parent's.
"""

from pydantic import BaseModel

from app.domain.ids import Id
from app.domain.naming import normalize
from app.domain.rules.dice import Rng
from app.domain.world.calendar import Calendar
from app.domain.world.clock import date_of
from app.domain.world.location import Location, WeatherExposure
from app.domain.world.region import Region, SeasonWeather, Weather, WeatherState
from app.domain.world.time import GameTime


class LocalWeather(BaseModel):
    """What a location experiences now; `weather` is None when it has none (indoors, or no
    region up the hierarchy defines weather)."""

    exposure: WeatherExposure
    weather: WeatherState | None = None
    region_id: Id | None = None  # the region whose weather this is


def has_own_weather(weather: Weather) -> bool:
    return weather.dynamic and any(s.weather_types for s in weather.seasons)


def _season_entry(weather: Weather, season: str) -> SeasonWeather:
    """Legacy: the entry with the season's name, else the first one."""
    usable = [s for s in weather.seasons if s.weather_types]
    return next((s for s in usable if normalize(s.season) == normalize(season)), usable[0])


def roll_weather(weather: Weather, season: str, now: GameTime, rng: Rng) -> WeatherState:
    entry = _season_entry(weather, season)
    total = sum(t.relative_frequency for t in entry.weather_types)
    roll, cursor = rng.randint(1, total), 0
    chosen = entry.weather_types[-1]
    for weather_type in entry.weather_types:
        cursor += weather_type.relative_frequency
        if roll <= cursor:
            chosen = weather_type
            break
    low, high = sorted((chosen.min_minutes, chosen.max_minutes))
    duration = max(1, rng.randint(low, high))
    return WeatherState(
        season=entry.season,
        name=chosen.name,
        description=chosen.description,
        duration_minutes=duration,
        next_change_minutes=now.total_minutes + duration,
    )


def season_name(calendar: Calendar, now: GameTime) -> str:
    return calendar.seasons[date_of(calendar, now).season].name


def is_current(state: WeatherState | None, weather: Weather, season: str, now: GameTime) -> bool:
    if state is None:
        return False
    entry = _season_entry(weather, season)
    return (
        normalize(state.season) == normalize(entry.season)
        and now.total_minutes < state.next_change_minutes
    )


def update_weather(
    regions: dict[str, Region], calendar: Calendar, now: GameTime, rng: Rng
) -> list[str]:
    """Rolls new weather for every region whose weather ran out or whose season changed;
    returns their ids (sorted, so the RNG order is stable)."""
    season = season_name(calendar, now)
    changed = []
    for region_id in sorted(regions):
        region = regions[region_id]
        if has_own_weather(region.weather) and not is_current(
            region.weather_state, region.weather, season, now
        ):
            region.weather_state = roll_weather(region.weather, season, now, rng)
            changed.append(region_id)
    return changed


def weather_region(regions: dict[str, Region], region_id: str | None) -> Region | None:
    """The region whose weather applies: this one, or the nearest ancestor with weather."""
    seen: set[str] = set()
    while region_id is not None and region_id in regions and region_id not in seen:
        seen.add(region_id)
        region = regions[region_id]
        if has_own_weather(region.weather):
            return region
        region_id = region.parent_region_id
    return None


def exposure(location: Location) -> WeatherExposure:
    """Legacy `resolveEffectiveLocationWeatherExposure`: the location's own setting, else
    exposed. The legacy name heuristic (" interior" / " exterior") is not ported: the code
    does not parse names in the campaign language (F-04)."""
    explicit = location.generation_hints.weather or (location.stub and location.stub.weather)
    return explicit or WeatherExposure.EXPOSED


def local_weather(regions: dict[str, Region], location: Location) -> LocalWeather:
    scope = exposure(location)
    if scope is WeatherExposure.NONE:
        return LocalWeather(exposure=scope)
    source = weather_region(regions, location.region_id)
    if source is None:
        return LocalWeather(exposure=scope)
    return LocalWeather(exposure=scope, weather=source.weather_state, region_id=source.id)
