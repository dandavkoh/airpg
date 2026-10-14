"""Regions (FP-061, FP-062, FP-071, FP-077). Source: `Region.js` (`toJSON`),
`pendingRegionStubs.json`.

Region membership is derived from `Location.region_id` (legacy also kept `locationIds`).
"""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.characters.status_effects import StatusEffect
from app.domain.fields import Count, Level, Minutes, Name, Text
from app.domain.ids import Id
from app.domain.world.location import WeatherExposure


class BlueprintExit(BaseModel):
    target: Name  # blueprint name within the region; resolved when the region is generated
    travel_minutes: Minutes = 0


class LocationBlueprint(BaseModel):
    """Planned location of a generated region (names, not ids: nothing exists yet)."""

    name: Name
    aliases: list[Name] = []
    short_description: Text = ""
    description: Text = ""
    controlling_faction: Name | None = None
    exits: list[BlueprintExit] = []
    weather: WeatherExposure | None = None
    npcs: int = Field(0, ge=0)
    hostiles: int = Field(0, ge=0)
    relative_level: int = 0


class WeatherType(BaseModel):
    name: Name
    description: Text = ""
    relative_frequency: Count = 1
    min_minutes: Minutes
    max_minutes: Minutes


class SeasonWeather(BaseModel):
    season: Name
    weather_types: list[WeatherType] = []


class Weather(BaseModel):
    dynamic: bool = True
    seasons: list[SeasonWeather] = []


class WeatherState(BaseModel):
    season: Name
    name: Name
    description: Text = ""
    duration_minutes: Minutes
    next_change_minutes: Minutes  # absolute world minute of the next change


class Region(BaseModel):
    id: Id
    name: Name
    description: Text = ""
    short_description: Text = ""
    parent_region_id: Id | None = None
    entrance_location_id: Id | None = None
    controlling_faction_id: Id | None = None
    average_level: Level = 1
    important_npcs: int = Field(0, ge=0)
    location_blueprints: list[LocationBlueprint] = []
    character_concepts: list[Text] = []
    enemy_concepts: list[Text] = []
    random_events: list[Text] = []
    secrets: list[Text] = []
    status_effects: list[StatusEffect] = []
    weather: Weather = Weather()
    weather_state: WeatherState | None = None
    is_vehicle: bool = False
    danger_modifier: int = Field(0, ge=-4, le=4)  # FP-073, legacy Region.dangerModifier


class RegionRelation(StrEnum):
    WITHIN = "within"
    ADJACENT = "adjacent"


class RegionStub(BaseModel):
    """A region that is planned but not generated yet; entered through a stub location."""

    id: Id
    name: Name
    description: Text = ""
    relation: RegionRelation
    relative_level: int = 0
    source_region_id: Id
    parent_region_id: Id | None = None
    entrance_stub_id: Id  # the stub location that leads into it
    exit_location_id: Id  # the existing location the entrance hangs off
    controlling_faction_id: Id | None = None
    travel_minutes: Minutes = 0
