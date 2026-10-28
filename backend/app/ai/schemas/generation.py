"""Output of the world generators (FP-060, FP-061, FP-062, FP-080; legacy
`prompts/_includes/{region-generator,location-generator-stub,npc-generator-single,
thing-generator-single}.njk`, XML → JSON per ADR-04).

Format only. Places inside one plan refer to each other by name (nothing has an id yet);
`app/ai/proposals.py` resolves names, enforces bounds and builds the commands.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.domain.characters.actor import MAX_GOALS
from app.domain.characters.attributes import Rating
from app.domain.fields import Label, Minutes, Name, Text
from app.domain.items.thing import ThingKind
from app.domain.world.location import WeatherExposure
from app.domain.world.region import RegionRelation

Level = Field(0, ge=-3, le=3, description="Relative to the surrounding area.")
Count = Field(0, ge=0, le=4)


class _Plan(BaseModel):
    # Extra fields are dropped, not repaired (B8 smoke: a `description` per planned location
    # cost a repair call); missing and malformed fields are still refused.
    model_config = ConfigDict(extra="ignore", frozen=True)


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
    attribute_bonuses: dict[str, Annotated[int, Field(ge=-4, le=4)]] = Field(
        default={},
        max_length=6,
        description="Only for items with a gear slot: up to 6 attributes that fit the item, "
        "most fitting first, each -4 (much worse) to 4 (much better). The item's rarity decides "
        "how many of them count (rarer: more) and how strong they get.",
    )


class AbilityPlan(_Plan):
    """A narrative ability (legacy ability cards): no mechanics and no level of its own; it grows
    with its owner (FP-034)."""

    name: Name
    description: Text
    short_description: Text = ""
    type: Literal["Active", "Passive", "Triggered"]


MAX_START_SPELLS = 3


class SpellPlan(_Plan):
    """A starting spell (FP-182): costs mana by its usage, no level of its own; it grows with
    the caster."""

    name: Name
    description: Text = Field(min_length=1)
    mana_usage: Literal["low", "medium", "high"]
    effect_summary: Text = Field(min_length=1, description="What the spell does, briefly.")


MAX_NPC_ABILITIES, MAX_NPC_SPELLS = 12, 6

StartMemories = Annotated[
    list[Text],
    Field(
        max_length=5,
        description="3 to 5 memories from their past, each one sentence in their own view: "
        "people they know and how they feel about them, what shaped them.",
    ),
]

POWERS = (
    "fitting who they are and their level: an ordinary person has none or one modest one, "
    "a veteran or master several strong ones"
)


class NpcPlan(_Plan):
    """Items with a gear slot are worn automatically (FP-043)."""

    name: Name
    aliases: list[Name] = Field(
        default=[], max_length=3, description="Short name forms used in dialogue, e.g. Sam."
    )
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
    goals: list[Text] = Field(default=[], max_length=MAX_GOALS)
    memories: StartMemories = []
    important: bool = Field(False, description="A character the story will come back to.")
    routine: dict[Literal["dawn", "day", "dusk", "night"], Name] = Field(
        default={},
        description="Where they are in each part of the day: exact names of places in this "
        "region (this place included); empty for visitors and wanderers.",
    )
    items: list[ThingPlan] = Field(default=[], max_length=4, description="What they carry.")
    abilities: list[AbilityPlan] = Field(
        default=[], max_length=MAX_NPC_ABILITIES, description=f"Talents and techniques {POWERS}."
    )
    spells: list[SpellPlan] = Field(
        default=[],
        max_length=MAX_NPC_SPELLS,
        description=f"Only for a character who works magic; spells {POWERS}.",
    )


class ExitPlan(_Plan):
    to: Name = Field(description="Exact name of another location in this plan.")
    travel_minutes: Minutes = Field(ge=1)


class VehicleStop(_Plan):
    location: Name = Field(description="Exact name of a location.")
    region: Name | None = Field(
        None,
        description="Exact name of one of your region exits or of a known region; null when "
        "the location is in this region.",
    )


class VehiclePlan(_Plan):
    """FP-068 (legacy region generator `<vehicles>`): a vehicle standing at its location.
    "large" is one location, "huge" a region of its own (several rooms); smaller vehicles
    (a horse, a bike) are not places and are left out."""

    name: Name
    description: Text
    short_description: Text = ""
    size: Literal["large", "huge"]
    destinations: list[VehicleStop] = Field(
        default=[], max_length=6, description="Its fixed route; empty when it has none."
    )
    icon: Label = Field("", description="One emoji.")


class LocationPlan(_Plan):
    name: Name
    short_description: Text
    relative_level: int = Level
    npcs: int = Count
    hostiles: int = Count
    weather: WeatherExposure
    exits: list[ExitPlan] = Field(default=[], max_length=6)
    vehicles: list[VehiclePlan] = Field(default=[], max_length=2, description="Standing here.")


class RegionExitPlan(_Plan):
    """A neighbouring region, reached from one location of this region."""

    name: Name
    description: Text
    relation: RegionRelation
    relative_level: int = Field(1, ge=0, le=4)
    from_location: Name = Field(description="Exact name of the location in this plan.")
    travel_minutes: Minutes = Field(ge=1)


class WeatherTypePlan(_Plan):
    name: Name = Field(description='e.g. "Clear", "Rain", "Fog"; never a time of day.')
    description: Text = Field(description="Ten words or fewer.")
    relative_frequency: int = Field(ge=1, le=10, description="How common, 1-10.")
    min_minutes: Minutes = Field(ge=1)
    max_minutes: Minutes = Field(ge=1)


class SeasonWeatherPlan(_Plan):
    season: Name = Field(description="Exact season name of the calendar.")
    weather_types: list[WeatherTypePlan] = Field(min_length=1, max_length=8)


class RegionWeatherPlan(_Plan):
    """Dynamic weather per season (legacy region `<weather>`); generally true outdoors."""

    dynamic: bool
    seasons: list[SeasonWeatherPlan] = Field(default=[], max_length=12)


class RegionPlan(_Plan):
    """The first location is the entrance."""

    description: Text
    short_description: Text = ""
    weather: RegionWeatherPlan | None = Field(
        None, description="null = the weather of the surrounding region applies."
    )
    random_events: list[Text] = Field(
        default=[],
        max_length=5,
        description="1-2 sentence story events that could happen here at random (FP-018).",
    )
    important_npcs: int = Field(
        0,
        ge=0,
        le=4,
        description="Important or prominent characters across the whole region (0-4, as "
        "appropriate); they are placed as the locations are explored.",
    )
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
    random_events: list[Text] = Field(
        default=[],
        max_length=5,
        description="1-2 sentence story events that could happen here at random (FP-018).",
    )


class HostileArrival(_Plan):
    """FP-073: hostiles who came while the player was away (legacy hostile presence)."""

    npcs: list[NpcPlan] = Field(min_length=1, max_length=4)


class FactionRelationPlan(_Plan):
    faction: Name = Field(description="Exact name of another faction.")
    status: Label = Field(description="allied, friendly, neutral, rival, hostile, ...")


class FactionPlan(_Plan):
    """Legacy `faction-generator.xml.njk`, condensed."""

    name: Name
    short_description: Text
    description: Text = ""
    home_region: Label = ""
    violence_level: int = Field(1, ge=0, le=5)
    tags: list[Label] = Field(default=[], max_length=6)
    goals: list[Text] = Field(default=[], max_length=4)
    relations: list[FactionRelationPlan] = Field(default=[], max_length=10)


class StandingPlan(_Plan):
    faction: Name = Field(description="Exact faction name.")
    reputation: int = Field(description="The player's starting reputation with it.")


class AbilityOptions(_Plan):
    abilities: list[AbilityPlan] = Field(max_length=12)


class NpcProgression(_Plan):
    """B8-03/B8-04 (legacy `levelup_abilities`, `respecNpcSkillsForCharacter`): abilities
    for the new levels and where the free points go."""

    abilities: list[AbilityPlan] = Field(default=[], max_length=60)
    attributes: dict[str, PositiveInt] = Field(default={}, description="Attribute id -> points.")
    skills: dict[str, PositiveInt] = Field(default={}, description="Skill id -> points.")


# A new game in three small answers (B8 smoke: one plan for everything was too much for a
# small model): new factions if wanted, the start region, the player's starting kit.


class NewFactionsPlan(_Plan):
    factions: list[FactionPlan] = Field(max_length=10)


class StartRegionPlan(RegionPlan):
    name: Name = Field(description="Name of the starting region.")


class StartKit(_Plan):
    player_items: list[ThingPlan] = Field(default=[], max_length=6)
    player_abilities: list[AbilityPlan] = Field(
        default=[], max_length=60, description="Starting abilities: 3 for each level, in all."
    )
    player_spells: list[SpellPlan] = Field(
        default=[], max_length=MAX_START_SPELLS, description="Only for a character who works magic."
    )
    faction_standings: list[StandingPlan] = Field(
        default=[], max_length=20, description="One per faction (FP-046)."
    )
