"""Locations (FP-060, FP-062, FP-067, FP-068, FP-071, FP-073). Source: `Location.js`
(`getDetails`), `VehicleInfo.js`, `LocationWeatherExposure.js`.

A location belongs to exactly one region (`region_id`); an unexpanded stub may belong to a
pending `RegionStub` instead (legacy region-entry stubs). Who is here is derived from
`Actor.location_id`; loose things are held in `things` (item id -> stack count). Exits are
stored once in `GameState.exits` (legacy stored them twice).
"""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.characters.status_effects import StatusEffect
from app.domain.fields import Count, Label, Level, Name, Text
from app.domain.ids import Id
from app.domain.world.time import GameTime


class WeatherExposure(StrEnum):
    """Legacy `hasWeather`: yes / no / sheltered (null = not decided yet)."""

    EXPOSED = "exposed"
    NONE = "none"
    SHELTERED = "sheltered"


class GenerationHints(BaseModel):
    """Counts the location generator should produce (legacy `generationHints`)."""

    weather: WeatherExposure | None = None
    npcs: int | None = Field(default=None, ge=0)
    hostiles: int | None = Field(default=None, ge=0)
    items: int | None = Field(default=None, ge=0)
    scenery: int | None = Field(default=None, ge=0)


class StubInfo(BaseModel):
    """What the generator needs to expand a stub (legacy `stubMetadata`, prompt-only
    fields dropped, see docs/data-model.md)."""

    purpose: Text = ""
    short_description: Text = ""
    blueprint_description: Text = ""
    relative_level: int | None = None
    weather: WeatherExposure | None = None
    npcs: int | None = Field(default=None, ge=0)
    hostiles: int | None = Field(default=None, ge=0)
    origin_location_id: Id | None = None
    allow_rename: bool = False
    region_stub_id: Id | None = None  # region-entry stub: the pending region it opens
    suggested_exits: list[Name] = []


class PendingDestination(BaseModel):
    location_id: Id
    region_id: Id | None = None


class VehicleInfo(BaseModel):
    """A location that is a vehicle (FP-068). Times are game times. `whole_region`: the
    entrance of a region that is the vehicle (legacy "huge", `Region.vehicleInfo`); its other
    rooms travel along."""

    terrain_types: Label = ""
    icon: Label = ""
    destination_ids: list[Id] = []
    current_destination_id: Id | None = None
    pending_destination: PendingDestination | None = None
    departure: GameTime | None = None
    arrival: GameTime | None = None
    exit_id: Id | None = None
    whole_region: bool = False


class Location(BaseModel):
    id: Id
    name: Name
    description: Text = ""
    short_description: Text = ""
    region_id: Id
    base_level: Level = 1
    danger_level: Level = 1
    controlling_faction_id: Id | None = None
    image_id: Id | None = None
    is_stub: bool = False
    stub: StubInfo | None = None
    has_generated_stubs: bool = False
    visited: bool = False
    favorite: bool = False
    last_visited: GameTime | None = None
    generation_hints: GenerationHints = GenerationHints()
    character_concepts: list[Text] = []
    enemy_concepts: list[Text] = []
    random_events: list[Text] = []
    status_effects: list[StatusEffect] = []
    things: dict[Id, Count] = {}  # loose items and scenery here -> stack count
    vehicle: VehicleInfo | None = None
