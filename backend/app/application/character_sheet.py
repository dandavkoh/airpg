"""The player's character sheet (FP-141, FP-042, FP-043, FP-031): every value the sheet shows,
derived here so the client computes nothing (legacy `player-stats.js` read `Player.getStatus`).
"""

from pydantic import BaseModel, Field

from app.domain.characters.actor import (
    Actor,
    PointPools,
    attribute_modifier,
    effective_attribute,
    effective_skill,
    max_health,
    point_pools,
)
from app.domain.characters.attributes import Modifier, ModifierSource, default_attributes
from app.domain.characters.dispositions import dispositions, label
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.needs import Threshold, default_need_bars, threshold
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spells import Spell, spell_cost
from app.domain.ids import Id
from app.domain.items.load import Load, load
from app.domain.items.thing import Thing
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState


class ModifierLine(BaseModel):
    source: ModifierSource
    origin: str
    amount: int


class ValueLine(BaseModel):
    id: Id
    label: str
    base: int
    value: int  # base plus every modifier
    modifiers: list[ModifierLine]


class AttributeLine(ValueLine):
    bonus: int  # what the effective value adds to a check


class NeedLine(BaseModel):
    id: Id
    name: str
    value: float
    min: float
    max: float
    state: Threshold | None


class SlotLine(BaseModel):
    id: Id
    type: Id
    label: str
    item_id: Id | None


class InventoryLine(BaseModel):
    thing: Thing
    count: int
    slots: list[Id]  # where it is worn; empty when carried


class FeelingLine(BaseModel):
    """FP-040: one disposition axis of an NPC toward the player, with its threshold label."""

    kind: str
    value: int
    min: int
    max: int
    label: str


class SpellLine(BaseModel):
    """FP-182: a learned spell with its mana cost and whether the mana bar covers it now."""

    spell: Spell
    cost: float
    affordable: bool


def spell_lines(actor: Actor, rules: CampaignRules) -> list[SpellLine]:
    """FP-182: each learned spell with its cost at the caster's level and whether the mana covers
    it now; the sheet and the scene show the same lines."""
    return [
        SpellLine(
            spell=spell,
            cost=(cost := spell_cost(spell, rules.spells, actor.level)),
            affordable=actor.need_bars.get(rules.spells.need_bar, 0) >= cost,
        )
        for spell in actor.spells
    ]


def need_lines(actor: Actor) -> list[NeedLine]:
    """FP-039: each need bar with its range and the threshold reached (for bars in the UI)."""
    bars = default_need_bars().bars
    return [
        NeedLine(
            id=key,
            name=bars[key].name,
            value=value,
            min=bars[key].min,
            max=bars[key].max,
            state=threshold(bars[key], value),
        )
        for key, value in actor.need_bars.items()
        if key in bars
    ]


class CharacterSheet(BaseModel):
    player: Actor = Field(description="The character shown: the player, or any visible NPC.")
    max_health: int
    xp_threshold: float
    points: PointPools
    attributes: list[AttributeLine]
    skills: list[ValueLine]
    needs: list[NeedLine]
    load: Load = Field(description="What the character carries against the carrying capacity (kg).")
    gear: list[SlotLine]
    inventory: list[InventoryLine]
    spells: list[SpellLine] = Field(default=[], description="FP-182: cost formula and mana check.")
    implant_capacity: int = Field(1, description="FP-181: items per implant slot.")
    feelings: list[FeelingLine] = Field(
        default=[], description="An NPC's dispositions toward the player; empty for the player."
    )


def _lines(mods: list[Modifier], kind: str, target: str) -> list[ModifierLine]:
    return [
        ModifierLine(source=m.source, origin=m.origin, amount=m.amount)
        for m in mods
        if m.kind == kind and m.target == target
    ]


def character_sheet(
    state: GameState, rules: CampaignRules, actor_id: str | None = None
) -> CharacterSheet:
    player = state.actors[actor_id or state.player_id]
    external = external_modifiers(state, player)
    every = [m for e in player.status_effects for m in e.modifiers()] + external
    labels = default_attributes()
    return CharacterSheet(
        player=player,
        max_health=max_health(player, rules.character, external),
        xp_threshold=rules.character.xp_threshold,
        points=point_pools(player, rules.character, SkillRegistry(skills=state.skills)),
        attributes=[
            AttributeLine(
                id=key,
                label=labels[key].label if key in labels else key,
                base=base,
                value=(value := effective_attribute(player, key, external)),
                bonus=attribute_modifier(rules.character, value),
                modifiers=_lines(every, "attribute", key),
            )
            for key, base in player.attributes.items()
        ],
        skills=sorted(
            (
                ValueLine(
                    id=key,
                    label=state.skills[key].label if key in state.skills else key,
                    base=base,
                    value=effective_skill(player, key, external) or 0,
                    modifiers=_lines(every, "skill", key),
                )
                for key, base in player.skills.items()
            ),
            key=lambda line: line.label.lower(),
        ),
        needs=need_lines(player),
        load=load(state, player, rules.character),
        gear=[
            SlotLine(id=s.id, type=s.type, label=s.label, item_id=player.gear.get(s.id))
            for s in default_gear_slots().values()
        ],
        inventory=[
            InventoryLine(
                thing=state.things[key],
                count=count,
                slots=[slot for slot, item in player.gear.items() if item == key],
            )
            for key, count in player.inventory.items()
        ],
        feelings=_feelings(player, state.player_id),
        spells=spell_lines(player, rules),
        implant_capacity=rules.implant_capacity,
    )


def _feelings(actor: Actor, player_id: str) -> list[FeelingLine]:
    if actor.id == player_id:
        return []
    known = dispositions()
    return [
        FeelingLine(kind=kind, value=value, min=known.min, max=known.max, label=label(kind, value))
        for kind, value in actor.dispositions.get(player_id, {}).items()
        if kind in known.types
    ]
