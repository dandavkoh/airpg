"""External modifiers flow into checks and health (FP-031, FP-043, FP-180, FP-181)."""

import pytest

from app.domain.characters.actor import check_side, max_health
from app.domain.characters.attributes import ModifierSource
from app.domain.characters.status_effects import EffectModifier, StatusEffect
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from tests.factories import small_state

RULES = CampaignRules().character


@pytest.mark.feature("FP-043")
def test_gear_modules_implants_and_location_all_count() -> None:
    state = small_state()
    hero = state.actors["hero"]
    state.things["ember-crystal"].attribute_bonuses = {"dexterity": 2}  # installed in the sword
    state.things["eye"].attribute_bonuses = {"wisdom": 1}  # implant
    state.locations["square"].status_effects = [
        StatusEffect(
            id="smoke",
            name="Smoke",
            description="Thick smoke.",
            attributes=[EffectModifier(target="wisdom", amount=-3)],
        )
    ]
    mods = {(m.target, m.amount, m.source) for m in external_modifiers(state, hero)}
    assert mods == {
        ("strength", 1, ModifierSource.EQUIPMENT),  # the sword
        ("dexterity", 2, ModifierSource.EQUIPMENT),
        ("wisdom", 1, ModifierSource.EQUIPMENT),
        ("wisdom", -3, ModifierSource.LOCATION),
    }


@pytest.mark.feature("FP-043")
def test_modifiers_change_check_bonuses_and_max_health() -> None:
    state = small_state()
    hero = state.actors["hero"]
    state.things["sword"].attribute_bonuses = {"strength": 4, "constitution": 4}
    mods = external_modifiers(state, hero)
    plain = check_side(hero, RULES, skill=None, attribute="strength")
    geared = check_side(hero, RULES, skill=None, attribute="strength", modifiers=mods)
    assert (plain.attribute_bonus, geared.attribute_bonus) == (0, 2)
    assert max_health(hero, RULES, mods) > max_health(hero, RULES)


def test_unequipped_items_give_nothing() -> None:
    state = small_state()
    hero = state.actors["hero"]
    hero.gear = {}
    state.things["ember-crystal"].attribute_bonuses = {"dexterity": 2}
    targets = {m.target for m in external_modifiers(state, hero)}
    assert targets == set()  # implant 'eye' has no bonuses, the sword is not worn
