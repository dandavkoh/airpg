"""The player manages their character mid-campaign: own status effects (FP-038), resetting
attributes and skills (FP-033), abilities (FP-034) and spells (FP-182)."""

import pytest
from pydantic import TypeAdapter

from app.ai.proposals import apply_all, apply_changes
from app.ai.schemas.changes import AnyChange
from app.domain.characters.actor import ATTRIBUTE_BASELINE, SKILL_BASELINE, max_health
from app.domain.characters.spells import ManaUsage, Spell
from app.domain.characters.status_effects import StatusText
from app.domain.commands import (
    EditStatusEffect,
    ForgetAbilities,
    ForgetSpells,
    IncreaseAttribute,
    LearnSpell,
    RemoveSpell,
    ResetAttributes,
    ResetSkills,
    SwapSpell,
)
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from tests.factories import small_state

RULES = CampaignRules()
CHANGE: TypeAdapter[AnyChange] = TypeAdapter(AnyChange)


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


SPELL_RULES = CampaignRules(max_spells=1)


def _spell(spell_id: str, name: str) -> Spell:
    return Spell(
        id=spell_id, name=name, description="d", mana_usage=ManaUsage.LOW, effect_summary="e"
    )


def _caster(state: GameState) -> GameState:
    state.player_id = "hero"
    state.actors["hero"].spells = [_spell("spark", "Spark")]
    return state


@pytest.mark.feature("FP-182")
def test_the_player_learns_no_spell_beyond_the_limit_and_forgets_one_freely() -> None:
    state = _caster(small_state())
    with pytest.raises(RuleViolation) as full:
        apply_all(state, [LearnSpell(actor_id="hero", spell=_spell("frost", "Frost"))], SPELL_RULES)
    assert full.value.code == "spell_limit"
    emptied = apply_all(state, [RemoveSpell(actor_id="hero", spell_id="spark")], SPELL_RULES)
    assert emptied.actors["hero"].spells == []
    with pytest.raises(RuleViolation) as gone:
        apply_all(state, [RemoveSpell(actor_id="hero", spell_id="ghost")], SPELL_RULES)
    assert gone.value.code == "unknown_reference"


@pytest.mark.feature("FP-182")
def test_at_the_limit_a_learned_spell_waits_and_replaces_the_one_forgotten() -> None:
    rules = CampaignRules(max_spells=1, forget_to_learn=True)
    learn = CHANGE.validate_python(
        {
            "type": "spell_learned",
            "actor_id": "hero",
            "name": "Frost",
            "description": "Cold.",
            "mana_usage": "low",
            "effect_summary": "Chills.",
        }
    )
    state = apply_changes(_caster(small_state()), [learn], rules).state
    hero = state.actors["hero"]
    assert ([s.id for s in hero.spells], [s.id for s in hero.pending_spells]) == (
        ["spark"],
        ["frost"],
    )
    swapped = apply_all(state, [SwapSpell(actor_id="hero", forget_spell_id="spark")], rules)
    assert [s.id for s in swapped.actors["hero"].spells] == ["frost"]
    assert swapped.actors["hero"].pending_spells == []
    kept = apply_all(state, [SwapSpell(actor_id="hero", forget_spell_id=None)], rules)
    assert [s.id for s in kept.actors["hero"].spells] == ["spark"]
    with pytest.raises(RuleViolation) as nothing:
        apply_all(kept, [SwapSpell(actor_id="hero", forget_spell_id=None)], rules)
    assert nothing.value.code == "nothing_pending"


@pytest.mark.feature("FP-182")
def test_without_forgetting_to_learn_the_story_spell_at_the_limit_is_rejected() -> None:
    learn = CHANGE.validate_python(
        {
            "type": "spell_learned",
            "actor_id": "hero",
            "name": "Frost",
            "description": "Cold.",
            "mana_usage": "low",
            "effect_summary": "Chills.",
        }
    )
    result = apply_changes(_caster(small_state()), [learn], SPELL_RULES)
    assert [r.code for r in result.rejected] == ["spell_limit"]
