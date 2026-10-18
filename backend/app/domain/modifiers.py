"""External modifiers of an actor (FP-031, FP-043, FP-180, FP-181): everything legacy
`Player.getModifiedAttribute` adds besides the actor's own status effects.

- equipped items: `attribute_bonuses` and `effects_on_equipper`;
- modules installed in equipped items: `attribute_bonuses` and `effects_on_equipper`;
- implants: `attribute_bonuses` and `effects_on_equipper`;
- the current location: its `status_effects`.
"""

from app.domain.characters.actor import Actor
from app.domain.characters.attributes import Modifier, ModifierSource
from app.domain.characters.status_effects import StatusEffect
from app.domain.items.thing import Thing
from app.domain.state import GameState


def _bonuses(thing: Thing) -> list[Modifier]:
    return [
        Modifier(
            kind="attribute",
            target=a,
            amount=v,
            source=ModifierSource.EQUIPMENT,
            origin=thing.name,
        )
        for a, v in thing.attribute_bonuses.items()
    ]


def _effects(effects: list[StatusEffect], source: ModifierSource) -> list[Modifier]:
    return [m.model_copy(update={"source": source}) for e in effects for m in e.modifiers()]


def external_modifiers(state: GameState, actor: Actor) -> list[Modifier]:
    mods: list[Modifier] = []
    for item_id in dict.fromkeys(actor.gear.values()):  # an item in two slots counts once
        thing = state.things[item_id]
        mods += _bonuses(thing) + _effects(
            thing.effects_on_equipper, ModifierSource.EQUIPPER_EFFECT
        )
        for module_id in thing.installed_module_ids:
            module = state.things[module_id]
            mods += _bonuses(module) + _effects(
                module.effects_on_equipper, ModifierSource.EQUIPPER_EFFECT
            )
    for implant_id in (i for ids in actor.implants.values() for i in ids):
        implant = state.things[implant_id]
        mods += _bonuses(implant) + _effects(
            implant.effects_on_equipper, ModifierSource.EQUIPPER_EFFECT
        )
    location = state.locations.get(actor.location_id or "")
    if location is not None:
        mods += _effects(location.status_effects, ModifierSource.LOCATION)
    return mods
