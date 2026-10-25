"""Carrying capacity: what the player carries against strength (rules §13)."""

from pathlib import Path

import pytest

from app.ai.context import game_state
from app.ai.fake import FakeGateway
from app.domain.characters.actor import Ability, CharacterRules
from app.domain.items.load import load, travel_minutes
from app.domain.items.thing import Thing
from tests.factories import small_state
from tests.integration.test_background import _service

RULES = CharacterRules()


def test_load_counts_stacks_and_container_contents_against_strength_with_gear_bonus() -> None:
    state = small_state()
    hero = state.actors["hero"]
    state.things["bag"] = Thing(id="bag", name="Bag", weight=0.5, is_container=True)
    state.things["bag"].contents = {"rock": 2}
    state.things["rock"] = Thing(id="rock", name="Rock", weight=4)
    state.things["tea"] = state.things["tea"].model_copy(update={"weight": 0.25})
    hero.inventory["bag"] = 1

    result = load(state, hero, RULES)

    # sword 1.5 + tea 3 x 0.25 + bag 0.5 + rocks 2 x 4; the equipped sword gives strength +1
    assert (result.carried, result.capacity, result.overloaded) == (10.75, 55, False)


def test_over_capacity_is_overloaded_and_slows_travel() -> None:
    state = small_state()
    hero = state.actors["hero"]
    state.things["anvil"] = Thing(id="anvil", name="Anvil", weight=60)
    hero.inventory["anvil"] = 1

    assert load(state, hero, RULES).overloaded
    assert travel_minutes(state, 7, RULES) == 11  # ceil(7 x 1.5)
    assert 'capacity_kg="55.0" overloaded="true">The player carries more' in game_state(state)


def test_without_the_carry_attribute_the_baseline_counts() -> None:
    state = small_state()
    hero = state.actors["hero"]
    hero.attributes.pop("strength")
    hero.gear = {}

    assert load(state, hero, RULES).capacity == 50


@pytest.mark.anyio
async def test_an_overloaded_player_takes_longer_through_an_exit(tmp_path: Path) -> None:
    state = small_state()
    for e in state.exits.values():
        e.travel_minutes = 10
    state.things["anvil"] = Thing(id="anvil", name="Anvil", weight=60)
    state.actors["hero"].inventory["anvil"] = 1
    state.actors["hero"].party_member_ids = []
    state.actors["mira"].location_id = "kitchen"  # nobody stays behind to remember
    state.actors["hero"].abilities = [Ability(name=f"Knack {i}") for i in range(3)]
    before = state.time.minute
    service = _service(tmp_path, FakeGateway({}), state)

    view = await service.move("c", "e1")

    assert view.time.minute - before == 15
    assert view.load.overloaded
