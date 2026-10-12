"""Things: items and scenery (FP-080, FP-082, FP-083, FP-180, FP-181). Source: `Thing.js`
(`toJSON`), `legacy/docs/mods/modules.md` §"Thing Fields And Validation",
`legacy/modding/ActorAttachmentSystem.js` (`implantSlot`).

A thing has no stack count of its own: whoever holds it (actor inventory, location,
container) maps its id to the count, so a quantity exists in exactly one place.
"""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.domain.characters.status_effects import StatusEffect
from app.domain.fields import Count, Label, Level, Name, Text
from app.domain.ids import Id
from app.domain.world.time import GameTime


class ThingKind(StrEnum):
    ITEM = "item"
    SCENERY = "scenery"


class ContainerSeed(BaseModel):
    """Planned content, generated into real things when the container is opened (FP-082)."""

    name: Name
    count: Count = 1


class ModuleSlot(BaseModel):
    type: Id  # a `WorldProfile.module_slot_types` id
    label: Label | None = None


class Thing(BaseModel):
    id: Id
    name: Name
    kind: ThingKind = ThingKind.ITEM
    description: Text = ""
    short_description: Text = ""
    properties: Text = ""  # legacy metadata.properties: what the item does, in prose
    image_id: Id | None = None
    item_type: Label | None = None  # legacy itemTypeDetail: weapon, tool, consumable ...
    rarity: Label | None = None
    level: Level = 1
    relative_level: int = 0
    value: int | None = Field(default=None, ge=0)
    weight: float | None = Field(default=None, ge=0)
    gear_slot: Id | None = None  # gear slot *type* it can be equipped in (defs/gear_slots)
    attribute_bonuses: dict[Id, int] = {}
    effects_on_target: list[StatusEffect] = []
    effects_on_equipper: list[StatusEffect] = []
    status_effects: list[StatusEffect] = []
    is_crafting_station: bool = False
    is_processing_station: bool = False
    is_salvageable: bool = False
    is_vehicle: bool = False
    # containers (FP-082)
    is_container: bool = False
    requires_check_to_open: bool = False
    contents: dict[Id, Count] = {}  # held things -> stack count
    content_seeds: list[ContainerSeed] = []
    # harvesting (FP-083)
    is_harvestable: bool = False
    last_harvested: GameTime | None = None
    harvested_items: list[Name] = []
    # modules (FP-180) and implants (FP-181)
    module_slots: list[ModuleSlot] = []
    module_type: Id | None = None
    installed_module_ids: list[Id] = []
    implant_slot: Id | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Rules from `modules.md` that need no other entity; cross-entity rules live in
        the state invariants."""
        if (self.contents or self.content_seeds or self.requires_check_to_open) and not (
            self.is_container
        ):
            raise ValueError(f"{self.id}: only containers have contents")
        if self.module_slots and self.module_type:
            raise ValueError(f"{self.id}: a module cannot have module slots itself")
        if self.module_slots and (self.kind is not ThingKind.ITEM or not self.gear_slot):
            raise ValueError(f"{self.id}: only equippable items have module slots")
        if len(set(self.installed_module_ids)) != len(self.installed_module_ids):
            raise ValueError(f"{self.id}: a module is installed twice")
        if len(self.installed_module_ids) > len(self.module_slots):
            raise ValueError(f"{self.id}: more modules than module slots")
        return self
