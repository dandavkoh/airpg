"""Equipment slots (FP-043). Source: `defs/gear_slots.yaml`, `Player.js` `equipItem`,
`equipItemInSlot`. Legacy returned `true`, `false` or an error string; here every failure
is a `RuleViolation` with a stable code."""

from functools import cache

from pydantic import BaseModel

from app.domain import defs
from app.domain.characters.actor import Actor
from app.domain.errors import RuleViolation
from app.domain.ids import Id, slugify


class GearSlot(BaseModel):
    id: Id
    type: Id
    label: str


@cache
def default_gear_slots() -> dict[str, GearSlot]:
    """13 slot types, 17 slots; ids are label slugs (`"Right hand"` -> `right-hand`)."""
    raw = defs.load("gear_slots")
    assert isinstance(raw, dict)
    slots = {}
    for slot_type, labels in raw["gear_slots"].items():
        for label in [labels] if isinstance(labels, str) else labels:
            slots[slugify(label)] = GearSlot(id=slugify(label), type=slot_type, label=label)
    return slots


def equip(
    actor: Actor,
    item_id: str,
    item_slot_type: str,
    slot: str | None = None,
    slots: dict[str, GearSlot] | None = None,
) -> str:
    """Equip an inventory item; without `slot` the first free slot of its type is used,
    else the first slot (replacing its item). Returns the slot id."""
    slots = slots or default_gear_slots()
    if item_id not in actor.inventory:
        raise RuleViolation("item_not_found", f"{item_id!r} is not in {actor.id}'s inventory")
    candidates = [s.id for s in slots.values() if s.type == item_slot_type]
    if not candidates:
        raise RuleViolation("not_equippable", f"no slot of type {item_slot_type!r}")
    if slot is None:
        slot = next((s for s in candidates if s not in actor.gear), candidates[0])
    elif slot not in slots:
        raise RuleViolation("unknown_slot", f"unknown slot {slot!r}")
    elif slot not in candidates:
        raise RuleViolation(
            "incompatible_slot", f"{item_slot_type!r} item cannot go into {slots[slot].type!r}"
        )
    unequip(actor, item_id)
    actor.gear[slot] = item_id
    return slot


def unequip(actor: Actor, item_id: str) -> bool:
    slots = [slot for slot, equipped in actor.gear.items() if equipped == item_id]
    for slot in slots:
        del actor.gear[slot]
    return bool(slots)


def equipped_items(actor: Actor) -> frozenset[str]:
    return frozenset(actor.gear.values())
