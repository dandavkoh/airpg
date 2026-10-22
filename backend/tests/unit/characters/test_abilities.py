"""Abilities without a level (FP-034): the player owes `required` per level of their own, the
selection asks for what is still owed, and a known ability can be edited."""

import pytest

from app.domain.characters import abilities
from app.domain.characters.actor import Ability, Actor
from app.domain.errors import RuleViolation
from tests.factories import ATTRIBUTES

REQUIRED, OPTIONS = 3, 6
SIX = ("Iron Lungs", "Night Eyes", "Steady Hands", "Wolf Tongue", "Long Stride", "Calm Mind")


def player(level: int, *names: str) -> Actor:
    return Actor.model_validate(
        {
            "id": "player",
            "name": "Mara",
            "health": 20,
            "attributes": ATTRIBUTES,
            "level": level,
            "abilities": [{"name": n} for n in names],
        }
    )


def offer(actor: Actor, *names: str) -> None:
    pending = abilities.selection(actor, REQUIRED, OPTIONS)
    assert pending is not None
    actor.pending_abilities[pending.level] = [Ability(name=n) for n in names]


@pytest.mark.feature("FP-034")
def test_nothing_is_owed_when_every_level_has_its_abilities() -> None:
    assert abilities.selection(player(2, *SIX), REQUIRED, OPTIONS) is None


@pytest.mark.feature("FP-034")
def test_a_level_up_owes_three_new_abilities_from_six_options() -> None:
    pending = abilities.selection(player(2, *SIX[:3]), REQUIRED, OPTIONS)
    assert pending is not None
    assert (pending.level, pending.required, pending.options_to_generate) == (2, 3, 6)
    assert (pending.options_ready, pending.options) == (False, [])


@pytest.mark.feature("FP-034")
def test_a_selection_only_asks_for_what_is_still_owed() -> None:
    """An ability granted in between (e.g. by the game master) counts toward the total."""
    pending = abilities.selection(player(2, *SIX[:4]), REQUIRED, OPTIONS)
    assert pending is not None and (pending.level, pending.required) == (2, 2)


@pytest.mark.feature("FP-034")
def test_several_missing_level_ups_are_chosen_one_after_the_other() -> None:
    first = abilities.selection(player(3, *SIX[:3]), REQUIRED, OPTIONS)
    assert first is not None and (first.level, first.required) == (2, 3)


@pytest.mark.feature("FP-034")
def test_npcs_never_have_a_selection() -> None:
    npc = player(5)
    npc.is_npc = True
    assert abilities.selection(npc, REQUIRED, OPTIONS) is None


@pytest.mark.feature("FP-034")
def test_choosing_adds_the_picks_and_remembers_the_rest_as_declined() -> None:
    actor = player(2, "Trail Sense", "Quick Feet", "Keen Ear")
    offer(actor, *SIX)
    abilities.choose(actor, REQUIRED, OPTIONS, 2, list(SIX[:3]), [])
    known = sorted(["Trail Sense", "Quick Feet", "Keen Ear", *SIX[:3]])
    assert [a.name for a in actor.abilities] == known
    assert set(actor.declined_abilities) == set(SIX[3:])
    assert actor.pending_abilities == {}


@pytest.mark.feature("FP-034")
def test_editing_an_ability_changes_it_in_place() -> None:
    actor = player(1, "Iron Lungs", "Night Eyes")
    changed = Ability(
        name="Iron Lungs of the Deep", description="Holds breath for minutes.", type="Passive"
    )
    abilities.edit(actor, "iron lungs", changed)  # found like any name: case-insensitive
    assert [a.name for a in actor.abilities] == ["Iron Lungs of the Deep", "Night Eyes"]
    assert actor.abilities[0].description == "Holds breath for minutes."


@pytest.mark.feature("FP-034")
@pytest.mark.parametrize(
    ("name", "new_name", "code"),
    [("Flight", "Wings", "unknown_ability"), ("Iron Lungs", "night eyes", "duplicate")],
)
def test_an_edit_needs_a_known_ability_and_a_unique_name(
    name: str, new_name: str, code: str
) -> None:
    actor = player(1, "Iron Lungs", "Night Eyes")
    with pytest.raises(RuleViolation) as raised:
        abilities.edit(actor, name, Ability(name=new_name))
    assert raised.value.code == code
    assert [a.name for a in actor.abilities] == ["Iron Lungs", "Night Eyes"]
