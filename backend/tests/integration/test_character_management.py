"""The player manages their character mid-campaign: own status effects (FP-038), resetting
attributes and skills (FP-033), abilities (FP-034) and spells (FP-182)."""

import pytest

from app.ai.proposals import apply_all
from app.domain.characters.actor import ATTRIBUTE_BASELINE, SKILL_BASELINE, max_health
from app.domain.characters.status_effects import StatusText
from app.domain.commands import (
    EditStatusEffect,
    ForgetAbilities,
    ForgetSpells,
    IncreaseAttribute,
    ResetAttributes,
    ResetSkills,
)
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from tests.factories import small_state

RULES = CampaignRules()


def _hero(state: GameState) -> GameState:
    hero = state.actors["hero"]
    hero.attributes |= {"constitution": 14, "strength": 8}
    hero.skills = {"perception": 3}
    hero.health = max_health(hero, RULES.character)
    return state


@pytest.mark.feature("FP-038")
def test_a_status_effect_is_rewritten_and_keeps_its_modifiers() -> None:
    state = small_state()
    [warmed] = state.actors["hero"].status_effects
    text = StatusText(name="Glowing", description="Still warm.", remaining_minutes=None)
    edit = EditStatusEffect(actor_id="hero", effect_id=warmed.id, text=text)
    [edited] = apply_all(state, [edit], RULES).actors["hero"].status_effects
    assert (edited.id, edited.name, edited.description, edited.remaining_minutes) == (
        warmed.id,
        "Glowing",
        "Still warm.",
        None,
    )
    assert edited.attributes == warmed.attributes
    with pytest.raises(RuleViolation) as gone:
        apply_all(state, [EditStatusEffect(actor_id="hero", effect_id="ghost", text=text)], RULES)
    assert gone.value.code == "unknown_reference"


@pytest.mark.feature("FP-033")
def test_a_reset_frees_every_attribute_and_skill_point_and_only_clamps_health() -> None:
    state = _hero(small_state())
    before = state.actors["hero"].health
    resets = [ResetAttributes(actor_id="hero"), ResetSkills(actor_id="hero")]
    hero = apply_all(state, resets, RULES).actors["hero"]
    assert set(hero.attributes.values()) == {ATTRIBUTE_BASELINE}
    assert set(hero.skills.values()) == {SKILL_BASELINE}
    assert hero.health < before
    assert hero.health <= max_health(hero, RULES.character)


@pytest.mark.feature("FP-033")
def test_a_free_attribute_point_is_spent_and_none_beyond_the_pool() -> None:
    state = apply_all(small_state(), [ResetAttributes(actor_id="hero")], RULES)
    raised = apply_all(state, [IncreaseAttribute(actor_id="hero", attribute_id="wisdom")], RULES)
    assert raised.actors["hero"].attributes["wisdom"] == ATTRIBUTE_BASELINE + 1
    with pytest.raises(RuleViolation) as unknown:
        apply_all(state, [IncreaseAttribute(actor_id="hero", attribute_id="luck")], RULES)
    assert unknown.value.code == "unknown_attribute"
    many = [IncreaseAttribute(actor_id="hero", attribute_id="wisdom") for _ in range(100)]
    with pytest.raises(RuleViolation) as spent:
        apply_all(state, many, RULES)
    assert spent.value.code == "not_enough_points"


@pytest.mark.feature("FP-034")
def test_abilities_and_spells_are_forgotten() -> None:
    forget = [ForgetAbilities(actor_id="hero"), ForgetSpells(actor_id="hero")]
    hero = apply_all(small_state(), forget, RULES).actors["hero"]
    assert (hero.abilities, hero.spells) == ([], [])
