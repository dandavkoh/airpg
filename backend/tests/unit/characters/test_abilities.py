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


# --- the ability limit and forgetting to learn ------------------------------------------

NEW = ("Ash Skin", "Bird Call", "Cold Blood", "Dust Step", "Echo Sense", "Far Sight")


@pytest.mark.feature("FP-034")
def test_below_the_limit_only_the_room_left_is_owed() -> None:
    pending = abilities.selection(player(2, *SIX[:3]), REQUIRED, OPTIONS, limit=4)
    assert pending is not None and (pending.required, pending.forget) == (1, False)


@pytest.mark.feature("FP-034")
def test_at_the_limit_nothing_new_comes_without_forgetting_to_learn() -> None:
    assert abilities.selection(player(3, *SIX[:4]), REQUIRED, OPTIONS, limit=4) is None


@pytest.mark.feature("FP-034")
def test_at_the_limit_a_level_up_offers_new_ones_for_forgotten_ones_once() -> None:
    mara = player(3, *SIX[:4])
    pending = abilities.selection(mara, REQUIRED, OPTIONS, limit=4, forget=True)
    assert pending is not None
    assert (pending.level, pending.required, pending.forget) == (3, 3, True)
    mara.pending_abilities[3] = [Ability(name=n) for n in NEW]
    abilities.choose(
        mara, REQUIRED, OPTIONS, 3, ["Ash Skin"], [], ["Iron Lungs"], limit=4, forget=True
    )
    assert sorted(a.name for a in mara.abilities) == [
        "Ash Skin",
        "Night Eyes",
        "Steady Hands",
        "Wolf Tongue",
    ]
    assert abilities.selection(mara, REQUIRED, OPTIONS, limit=4, forget=True) is None
    mara.level = 4  # the next level-up asks again
    assert abilities.selection(mara, REQUIRED, OPTIONS, limit=4, forget=True) is not None


@pytest.mark.feature("FP-034")
def test_at_the_limit_keeping_every_ability_is_a_choice_too() -> None:
    mara = player(3, *SIX[:4])
    mara.pending_abilities[3] = [Ability(name=n) for n in NEW]
    abilities.choose(mara, REQUIRED, OPTIONS, 3, [], [], [], limit=4, forget=True)
    assert len(mara.abilities) == 4 and "Ash Skin" in mara.declined_abilities


@pytest.mark.feature("FP-034")
def test_each_new_ability_at_the_limit_needs_one_known_ability_forgotten() -> None:
    mara = player(3, *SIX[:4])
    mara.pending_abilities[3] = [Ability(name=n) for n in NEW]
    with pytest.raises(RuleViolation) as count:
        abilities.choose(mara, REQUIRED, OPTIONS, 3, ["Ash Skin"], [], [], limit=4, forget=True)
    assert count.value.code == "wrong_count"
    with pytest.raises(RuleViolation) as unknown:
        args = (["Ash Skin"], [], ["Ghost Walk"])
        abilities.choose(mara, REQUIRED, OPTIONS, 3, *args, limit=4, forget=True)
    assert unknown.value.code == "unknown_ability"
    assert len(mara.abilities) == 4


@pytest.mark.feature("FP-034")
def test_the_player_adds_and_forgets_abilities_within_the_limit() -> None:
    mara = player(1, *SIX[:2])
    abilities.add(mara, Ability(name="Ash Skin"), limit=3)
    with pytest.raises(RuleViolation) as full:
        abilities.add(mara, Ability(name="Bird Call"), limit=3)
    assert full.value.code == "ability_limit"
    with pytest.raises(RuleViolation) as twice:
        abilities.add(mara, Ability(name="ash skin"))
    assert twice.value.code == "duplicate"
    abilities.forget_one(mara, "IRON LUNGS")
    assert [a.name for a in mara.abilities] == ["Ash Skin", "Night Eyes"]
    with pytest.raises(RuleViolation) as gone:
        abilities.forget_one(mara, "Iron Lungs")
    assert gone.value.code == "unknown_ability"


# --- when abilities are learned: the schedule ---------------------------------------------


@pytest.mark.feature("FP-034")
@pytest.mark.parametrize(
    ("schedule", "levels"),
    [
        (abilities.LearnSchedule(), [1, 2, 3, 4, 5]),
        (abilities.LearnSchedule(every=2), [2, 4, 6, 8, 10]),
        (abilities.LearnSchedule(every=3), [3, 6, 9, 12, 15]),
        (abilities.LearnSchedule(kind="fibonacci"), [1, 2, 3, 5, 8]),
    ],
)
def test_a_schedule_names_the_levels_that_bring_abilities(
    schedule: abilities.LearnSchedule, levels: list[int]
) -> None:
    assert [schedule.level_of(n) for n in range(1, 6)] == levels
    assert schedule.count(levels[-1]) == 5 and schedule.count(levels[-1] - 1) == 4
    assert all(schedule.is_level(level) for level in levels)


@pytest.mark.feature("FP-034")
def test_between_scheduled_levels_nothing_is_owed() -> None:
    every_second = abilities.LearnSchedule(every=2)
    assert abilities.selection(player(1), REQUIRED, OPTIONS, schedule=every_second) is None
    pending = abilities.selection(player(2), REQUIRED, OPTIONS, schedule=every_second)
    assert pending is not None and pending.level == 2
    third = abilities.selection(player(3, *SIX[:3]), REQUIRED, OPTIONS, schedule=every_second)
    assert third is None
    fourth = abilities.selection(player(4, *SIX[:3]), REQUIRED, OPTIONS, schedule=every_second)
    assert fourth is not None and fourth.level == 4


@pytest.mark.feature("FP-034")
def test_a_fibonacci_schedule_skips_level_four() -> None:
    fib = abilities.LearnSchedule(kind="fibonacci")
    assert abilities.owed(player(4, *SIX[:3]), 1, fib) == 0  # levels 1, 2, 3 brought 3
    assert abilities.owed(player(5, *SIX[:3]), 1, fib) == 1


@pytest.mark.feature("FP-034")
def test_at_the_limit_forgetting_to_learn_only_happens_on_scheduled_levels() -> None:
    every_second = abilities.LearnSchedule(every=2)
    mara = player(3, *SIX[:4])
    args = (REQUIRED, OPTIONS)
    assert abilities.selection(mara, *args, 4, True, every_second) is None
    mara.level = 4
    assert abilities.selection(mara, *args, 4, True, every_second) is not None
