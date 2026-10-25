"""Carrying capacity (rules §13): everything an actor holds, container contents included,
against `carry attribute x carry_kg_per_point`. Over capacity the actor is overloaded and
the player's journeys take `overloaded_travel_factor` as long; nothing is refused."""

import math

from pydantic import BaseModel

from app.domain.characters.actor import (
    ATTRIBUTE_BASELINE,
    Actor,
    CharacterRules,
    effective_attribute,
)
from app.domain.ids import Id
from app.domain.modifiers import external_modifiers
from app.domain.state import GameState


class Load(BaseModel):
    carried: float  # kilograms
    capacity: float  # kilograms
    overloaded: bool


def _weight(state: GameState, items: dict[Id, int]) -> float:
    """Things without a weight weigh nothing."""
    total = 0.0
    for thing_id, count in items.items():
        thing = state.things[thing_id]
        total += count * ((thing.weight or 0) + _weight(state, thing.contents))
    return total


def load(state: GameState, actor: Actor, rules: CharacterRules) -> Load:
    attribute = rules.carry_attribute
    strength = (
        effective_attribute(actor, attribute, external_modifiers(state, actor))
        if attribute in actor.attributes
        else ATTRIBUTE_BASELINE
    )
    carried = round(_weight(state, actor.inventory), 2)
    capacity = max(0, strength) * rules.carry_kg_per_point
    return Load(carried=carried, capacity=capacity, overloaded=carried > capacity)


def travel_minutes(state: GameState, minutes: int, rules: CharacterRules) -> int:
    """The player's journey time: longer when overloaded."""
    if not load(state, state.actors[state.player_id], rules).overloaded:
        return minutes
    return math.ceil(minutes * rules.overloaded_travel_factor)
