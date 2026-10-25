"""NPC abilities and spells (FP-034, FP-182): a generated character starts with what fits its
kind and level, and every prompt's scene shows what the characters present can do."""

import pytest

from app.ai.context import game_state, scene_prompt
from app.ai.proposals import arrival_commands, detail_commands
from app.ai.schemas.background import NpcDetail, NpcDetails
from app.ai.schemas.generation import AbilityPlan, NpcPlan, SpellPlan
from app.domain.characters.actor import Ability
from app.domain.characters.spells import ManaUsage, Spell
from app.domain.commands import AddActor, UpdateActor
from app.domain.rules.campaign import CampaignRules
from tests.factories import small_state

RULES = CampaignRules()


def _ability(name: str) -> AbilityPlan:
    return AbilityPlan(name=name, description=f"{name}.", type="Passive")


def _spell(name: str, usage: str = "high") -> SpellPlan:
    return SpellPlan(
        name=name, description=f"{name}.", mana_usage=usage, effect_summary=f"Does {name}."
    )


@pytest.mark.feature("FP-182")
def test_the_scene_shows_what_the_characters_present_can_do() -> None:
    state = small_state()
    mira = state.actors["mira"]
    mira.abilities = [
        Ability(name="Iron Stomach", short_description="Eats anything.", type="Passive")
    ]
    mira.spells = [
        Spell(
            id="warm-broth",
            name="Warm Broth",
            description="A healing soup charm.",
            mana_usage=ManaUsage.LOW,
            effect_summary="Heals a little.",
        )
    ]
    mira.need_bars["mana"] = 40
    shown = game_state(state)
    assert "    Spells (has 40 mana):\n      - Warm Broth (costs " in shown
    assert " mana): Heals a little." in shown
    assert "    Abilities:\n      - Iron Stomach (Passive): Eats anything." in shown
    mira.is_dead = True
    assert "Warm Broth" not in game_state(state) and "Iron Stomach" not in game_state(state)


@pytest.mark.feature("FP-182")
def test_a_generated_character_starts_with_abilities_and_spells_that_fit_its_level() -> None:
    """At most `abilities_per_level` per level, each name once; a farmer may have nothing."""
    state = small_state()
    wizard = NpcPlan(
        name="Old Wizard",
        description="A great wizard.",
        abilities=[_ability(f"Lore {i}") for i in range(5)],
        spells=[_spell("Fireball"), _spell("fireball "), _spell("Shield", "low")],
    )
    farmer = NpcPlan(name="Tobin", description="A farmer.")
    commands = arrival_commands(state, "square", [wizard, farmer], RULES)
    old, tobin = [c.actor for c in commands if isinstance(c, AddActor)]
    assert len(old.abilities) == RULES.abilities_per_level * old.level
    assert [a.name for a in old.abilities] == [f"Lore {i}" for i in range(len(old.abilities))]
    assert [(s.name, s.mana_usage) for s in old.spells] == [
        ("Fireball", ManaUsage.HIGH),
        ("Shield", ManaUsage.LOW),
    ]
    assert len({s.id for s in old.spells}) == 2
    assert (tobin.abilities, tobin.spells) == ([], [])


@pytest.mark.feature("FP-182")
def test_a_sketched_character_gets_its_abilities_and_spells_in_the_background() -> None:
    state = small_state()
    mira = state.actors["mira"]
    mira.sketch, mira.abilities, mira.spells = True, [], []  # what `npc_appear` leaves
    details = NpcDetails(
        npcs=[
            NpcDetail(
                actor_id="mira",
                abilities=[_ability("Haggling")],
                spells=[_spell("Warm Broth", "low")],
            )
        ]
    )
    commands = detail_commands(state, details, {"mira"}, RULES)
    (update,) = [c for c in commands if isinstance(c, UpdateActor)]
    assert [a.name for a in update.actor.abilities] == ["Haggling"]
    assert [s.name for s in update.actor.spells] == ["Warm Broth"]


@pytest.mark.parametrize("task", ["npc_details", "expand_location", "hostile_arrival"])
def test_the_prompts_that_create_characters_ask_for_fitting_abilities_and_spells(
    task: str,
) -> None:
    state = small_state()
    context = {
        "npc_details": {"npcs": [state.actors["mira"]]},
        "expand_location": {
            "location": state.locations["store-door"],
            "origin": state.locations["square"],
            "existing_exits": [],
            "attributes": ["strength"],
            "gear_slots": ["hands"],
            "important_left": 0,
        },
        "hostile_arrival": {"location": state.locations["square"], "count": 1, "faction": None},
    }[task]
    prompt = scene_prompt(task, state, None, abilities_per_level=2, **context)
    assert '"abilities"' in prompt and '"spells"' in prompt
    assert "at most 2 per level" in prompt
