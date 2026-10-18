"""The player's character sheet (FP-141, FP-042, FP-043, FP-031): every value the sheet shows,
derived here so the client computes nothing (legacy `player-stats.js` read `Player.getStatus`).
"""

from pydantic import BaseModel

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
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.needs import Threshold, default_need_bars, threshold
from app.domain.characters.skills import SkillRegistry
from app.domain.ids import Id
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


class CharacterSheet(BaseModel):
    player: Actor
    max_health: int
    xp_threshold: float
    points: PointPools
    attributes: list[AttributeLine]
    skills: list[ValueLine]
    needs: list[NeedLine]
    gear: list[SlotLine]
    inventory: list[InventoryLine]


def _lines(mods: list[Modifier], kind: str, target: str) -> list[ModifierLine]:
    return [
        ModifierLine(source=m.source, origin=m.origin, amount=m.amount)
        for m in mods
        if m.kind == kind and m.target == target
    ]


def character_sheet(state: GameState, rules: CampaignRules) -> CharacterSheet:
    player = state.actors[state.player_id]
    external = external_modifiers(state, player)
    every = [m for e in player.status_effects for m in e.modifiers()] + external
    labels = default_attributes()
    bars = default_need_bars().bars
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
        needs=[
            NeedLine(
                id=key,
                name=bars[key].name,
                value=value,
                min=bars[key].min,
                max=bars[key].max,
                state=threshold(bars[key], value),
            )
            for key, value in player.need_bars.items()
            if key in bars
        ],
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
    )
