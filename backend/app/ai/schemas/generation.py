"""Output of the world generators (FP-060, FP-061, FP-062, FP-080; legacy
`prompts/_includes/{region-generator,location-generator-stub,npc-generator-single,
thing-generator-single}.njk`, XML → JSON per ADR-04).

Format only. Places inside one plan refer to each other by name (nothing has an id yet);
`app/ai/proposals.py` resolves names, enforces bounds and builds the commands.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.attributes import Rating
from app.domain.fields import Label, Minutes, Name, Text
from app.domain.items.thing import ThingKind
from app.domain.world.location import WeatherExposure
from app.domain.world.region import RegionRelation

Level = Field(0, ge=-3, le=3, description="Relative to the surrounding area.")
Count = Field(0, ge=0, le=4)


class _Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ThingPlan(_Plan):
    name: Name
    description: Text
    short_description: Text = ""
    kind: ThingKind = ThingKind.ITEM
    item_type: Label | None = Field(None, description="weapon, tool, armor, consumable, ...")
    gear_slot: Label | None = Field(None, description="Equipment slot type, or null.")
    value: int = Field(0, ge=0, description="Value in currency.")
    weight: float = Field(0, ge=0, description="Kilograms.")
    relative_level: int = Level


class NpcPlan(_Plan):
    """Items with a gear slot are worn automatically (FP-043)."""

    name: Name
    description: Text
    short_description: Text = ""
    class_name: Label = ""
    race: Label = ""
    gender: Label = ""
    faction: Name | None = Field(None, description="Exact faction name, or null.")
    is_hostile: bool = False
    relative_level: int = Level
    currency: int = Field(0, ge=0, le=10_000)
    attributes: dict[str, Rating] = Field(
        default={}, description="Attribute id -> rating; missing ones are average."
    )
    goals: list[Text] = Field(default=[], max_length=4)
    items: list[ThingPlan] = Field(default=[], max_length=4, description="What they carry.")


class ExitPlan(_Plan):
    to: Name = Field(description="Exact name of another location in this plan.")
    travel_minutes: Minutes = Field(ge=1)


class LocationPlan(_Plan):
    name: Name
    short_description: Text
    relative_level: int = Level
    npcs: int = Count
    hostiles: int = Count
    weather: WeatherExposure
    exits: list[ExitPlan] = Field(default=[], max_length=6)


class RegionExitPlan(_Plan):
    """A neighbouring region, reached from one location of this region."""

    name: Name
    description: Text
    relation: RegionRelation
    relative_level: int = Field(1, ge=0, le=4)
    from_location: Name = Field(description="Exact name of the location in this plan.")
    travel_minutes: Minutes = Field(ge=1)


class RegionPlan(_Plan):
    """The first location is the entrance."""

    description: Text
    short_description: Text = ""
    locations: list[LocationPlan] = Field(min_length=1, max_length=8)
    region_exits: list[RegionExitPlan] = Field(default=[], max_length=4)


class NewExitPlan(_Plan):
    kind: Literal["location", "region"]
    name: Name
    description: Text
    travel_minutes: Minutes = Field(ge=1)


class LocationDetails(_Plan):
    """Everything a stub needs to become a full location, in one call."""

    description: Text
    short_description: Text
    danger_level: int = Field(1, ge=1, le=5)
    weather: WeatherExposure
    npcs: list[NpcPlan] = Field(default=[], max_length=4)
    things: list[ThingPlan] = Field(default=[], max_length=8)
    new_exits: list[NewExitPlan] = Field(default=[], max_length=4)


class NewGamePlan(_Plan):
    region_name: Name
    region: RegionPlan
    player_items: list[ThingPlan] = Field(default=[], max_length=6)
