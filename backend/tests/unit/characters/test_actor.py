from typing import Any

import pytest
from pydantic import ValidationError

from app.domain.characters.actor import (
    Actor,
    CharacterRules,
    attribute_modifier,
    change_health,
    check_side,
    effective_attribute,
    effective_skill,
    increase_skill,
    max_health,
    new_actor,
    point_pools,
    reconcile_health,
    regenerate_health,
    set_attribute,
    set_level,
    set_skill,
)
from app.domain.characters.attributes import Modifier, ModifierSource, default_attributes
from app.domain.characters.skills import SkillDefinition, SkillRegistry
from app.domain.errors import RuleViolation
from app.domain.rules.dice import Rng

RULES = CharacterRules()
LEGACY_TEST_RULES = CharacterRules(base_health_per_level=10)  # legacy fixture config


def make(rules: CharacterRules = RULES, **kwargs: Any) -> tuple[Actor, SkillRegistry]:
    registry = SkillRegistry.default()
    return new_actor(rules, registry, id="hero", name="Hero", **kwargs), registry


def mod(target: str, amount: int, source: ModifierSource = ModifierSource.EQUIPMENT) -> Modifier:
    return Modifier(kind="attribute", target=target, amount=amount, source=source)


# --- FP-030 actor ------------------------------------------------------------------


@pytest.mark.feature("FP-030")
def test_new_actor_has_default_attributes_all_skills_and_full_health() -> None:
    actor, registry = make()
    assert actor.attributes == {key: 10 for key in default_attributes()}
    assert len(actor.attributes) == 7
    assert actor.skills == dict.fromkeys(registry.skills, 1)
    assert actor.health == max_health(actor, RULES) == 25


@pytest.mark.feature("FP-030")
def test_actor_roundtrips_through_json() -> None:
    actor, _ = make(is_npc=True, level=3)
    assert Actor.model_validate_json(actor.model_dump_json()) == actor


@pytest.mark.feature("FP-030")
@pytest.mark.parametrize("bad", [{"id": "Bad Id"}, {"health": -1}, {"level": 0}, {"name": ""}])
def test_actor_validates_fields(bad: dict[str, object]) -> None:
    actor, _ = make()
    with pytest.raises(ValidationError):
        Actor.model_validate(actor.model_dump() | bad)


# --- FP-031 attributes, BUG-02 -----------------------------------------------------


@pytest.mark.feature("FP-031")
@pytest.mark.parametrize("source", list(ModifierSource))
def test_every_modifier_source_adds_to_the_effective_attribute(source: ModifierSource) -> None:
    actor, _ = make()
    modifiers = [mod("strength", 3, source), mod("dexterity", 5, source)]
    assert effective_attribute(actor, "strength", modifiers) == 13


@pytest.mark.feature("FP-031")
def test_modifier_sources_stack_and_skill_modifiers_apply_to_skills() -> None:
    actor, _ = make()
    modifiers = [
        mod("strength", 2, ModifierSource.EQUIPMENT),
        mod("strength", -1, ModifierSource.STATUS_EFFECT),
        mod("strength", 1, ModifierSource.LOCATION),
        Modifier(kind="skill", target="stealth", amount=2, source=ModifierSource.EQUIPMENT),
    ]
    assert effective_attribute(actor, "strength", modifiers) == 12
    assert effective_skill(actor, "stealth", modifiers) == 3


def test_unknown_attribute_is_an_error() -> None:
    actor, _ = make()
    with pytest.raises(RuleViolation) as info:
        effective_attribute(actor, "sanity")
    assert info.value.code == "unknown_attribute"


@pytest.mark.feature("BUG-02")
@pytest.mark.parametrize(
    ("value", "bonus"), [(1, -5), (8, -1), (9, -1), (10, 0), (11, 0), (12, 1), (15, 2), (20, 5)]
)
def test_regression_one_attribute_bonus_formula(value: int, bonus: int) -> None:
    assert attribute_modifier(RULES, value) == bonus


@pytest.mark.feature("BUG-02")
def test_regression_checks_use_the_same_formula_and_it_is_configurable() -> None:
    actor, _ = make()
    actor.attributes["dexterity"] = 14
    assert check_side(actor, RULES, skill="stealth", attribute="dexterity").attribute_bonus == 2
    legacy_style = CharacterRules(attribute_modifier="floor(value / 2)")
    assert (
        check_side(actor, legacy_style, skill="stealth", attribute="dexterity").attribute_bonus == 7
    )


@pytest.mark.feature("FP-031")
def test_check_side_without_attribute_has_no_bonus() -> None:
    actor, _ = make()
    assert check_side(actor, RULES, skill="stealth", attribute=None).attribute_bonus == 0


# --- FP-032 skills, BUG-06 ---------------------------------------------------------


@pytest.mark.feature("FP-032")
def test_default_registry_has_21_skills_with_slug_ids() -> None:
    registry = SkillRegistry.default()
    assert len(registry.skills) == 21
    assert registry.skills["sleight-of-hand"].label == "Sleight of Hand"
    assert registry.skills["farming-botany"].label == "Farming/Botany"


@pytest.mark.feature("FP-032")
def test_skill_lookup_is_case_insensitive_by_id_or_label() -> None:
    registry = SkillRegistry.default()
    registry.add(SkillDefinition(id="psi", label="Psionics"))
    for name in ["sleight of hand", "Sleight-Of-Hand", " SLEIGHT OF HAND "]:
        found = registry.find(name)
        assert found is not None and found.id == "sleight-of-hand"
    found = registry.find("psionics")
    assert found is not None and found.id == "psi"
    assert registry.find("Basket Weaving") is None


@pytest.mark.feature("BUG-06")
def test_regression_unknown_skill_is_not_registered_and_counts_as_missing() -> None:
    actor, registry = make()
    before = registry.model_copy(deep=True)
    side = check_side(actor, RULES, skill="basket-weaving", attribute="dexterity")
    assert side.skill is None
    assert registry.find("Basket Weaving") is None
    assert registry == before
    assert "basket-weaving" not in actor.skills
    with pytest.raises(RuleViolation) as info:
        increase_skill(actor, RULES, registry, "basket-weaving")
    assert info.value.code == "unknown_skill"


@pytest.mark.feature("FP-032")
def test_new_skills_only_through_explicit_add() -> None:
    registry = SkillRegistry.default()
    registry.add(SkillDefinition(id="hacking", label="Hacking", attribute="intelligence"))
    assert registry.find("Hacking") is not None
    with pytest.raises(RuleViolation):
        registry.add(SkillDefinition(id="hacking", label="Hacking"))


# --- FP-033 point pools, BUG-07 ----------------------------------------------------


@pytest.mark.feature("FP-033")
def test_point_pools_at_level_one() -> None:
    actor, registry = make()
    pools = point_pools(actor, RULES, registry)
    assert (pools.attribute_total, pools.attribute_remaining) == (4, 4)  # ceil(1 * 7 / 2)
    assert (pools.skill_total, pools.skill_remaining) == (5, 5)  # 1 * ceil(21 / 5)


@pytest.mark.feature("FP-033")
def test_spending_points_and_lowering_attributes() -> None:
    actor, registry = make()
    set_attribute(actor, RULES, registry, "strength", 13)
    assert point_pools(actor, RULES, registry).attribute_remaining == 1
    with pytest.raises(RuleViolation) as info:
        set_attribute(actor, RULES, registry, "dexterity", 12)
    assert info.value.code == "not_enough_points"
    set_attribute(actor, RULES, registry, "luck", 8)  # lowering frees points
    set_attribute(actor, RULES, registry, "dexterity", 13)
    assert point_pools(actor, RULES, registry).attribute_remaining == 0


@pytest.mark.feature("FP-033")
def test_skill_points_are_checked_on_every_write_path() -> None:
    actor, registry = make()
    assert increase_skill(actor, RULES, registry, "stealth", 4) == 5
    with pytest.raises(RuleViolation):
        increase_skill(actor, RULES, registry, "perception", 2)
    with pytest.raises(RuleViolation):
        set_skill(actor, RULES, registry, "perception", 3)
    set_skill(actor, RULES, registry, "stealth", 1)  # lowering is always allowed
    set_skill(actor, RULES, registry, "perception", 5)
    assert point_pools(actor, RULES, registry).skill_remaining == 1
    with pytest.raises(RuleViolation):
        increase_skill(actor, RULES, registry, "stealth", 0)


@pytest.mark.feature("FP-033")
def test_pools_grow_with_level() -> None:
    actor, registry = make(level=3)
    pools = point_pools(actor, RULES, registry)
    assert (pools.attribute_total, pools.skill_total) == (11, 15)


@pytest.mark.feature("BUG-07")
def test_regression_uniform_attribute_skill_and_level_bounds() -> None:
    rules = CharacterRules(max_attribute=18, max_skill="5")
    actor, registry = make(rules, level=20)
    for value in (0, 19):
        with pytest.raises(RuleViolation) as info:
            set_attribute(actor, rules, registry, "strength", value)
        assert info.value.code == "attribute_out_of_range"
    set_attribute(actor, rules, registry, "strength", 18)
    with pytest.raises(RuleViolation) as info:
        set_skill(actor, rules, registry, "stealth", 6)
    assert info.value.code == "skill_out_of_range"
    for level in (0, 21):
        with pytest.raises(RuleViolation) as info:
            set_level(actor, rules, level)
        assert info.value.code == "level_out_of_range"
    with pytest.raises(RuleViolation):
        make(level=21)


# --- FP-036 health ------------------------------------------------------------------


@pytest.mark.feature("FP-036")
@pytest.mark.parametrize(
    ("con", "level", "base", "expected"),
    [(10, 1, 15, 25), (10, 1, 10, 20), (10, 2, 10, 25), (15, 3, 15, 45), (1, 1, -50, 1)],
)
def test_max_health_formula(con: int, level: int, base: float, expected: int) -> None:
    rules = CharacterRules(base_health_per_level=base)
    actor, _ = make(rules, level=level)
    actor.attributes["constitution"] = con
    assert max_health(actor, rules) == expected


@pytest.mark.feature("FP-036")
def test_health_can_be_fractional_and_is_clamped() -> None:
    actor, _ = make(LEGACY_TEST_RULES)
    actor.health = 10.25
    assert change_health(actor, LEGACY_TEST_RULES, -0.5) == -0.5
    assert actor.health == 9.75
    change_health(actor, LEGACY_TEST_RULES, -100)
    assert actor.health == 0
    change_health(actor, LEGACY_TEST_RULES, 1000)
    assert actor.health == 20


@pytest.mark.feature("FP-036")
def test_set_level_keeps_the_health_ratio() -> None:
    actor, _ = make(LEGACY_TEST_RULES)
    actor.health = 5.5
    set_level(actor, LEGACY_TEST_RULES, 2)
    assert max_health(actor, LEGACY_TEST_RULES) == 25
    assert actor.health == pytest.approx(6.875)


@pytest.mark.feature("FP-036")
def test_regeneration_over_a_day_matches_legacy() -> None:
    actor, _ = make(LEGACY_TEST_RULES)
    actor.health = 10
    healed = regenerate_health(actor, LEGACY_TEST_RULES, 1440)
    assert healed == pytest.approx(5, abs=1e-6)
    assert actor.health == pytest.approx(15, abs=1e-6)


@pytest.mark.feature("FP-036")
def test_regeneration_is_capped_and_time_cannot_run_backwards() -> None:
    actor, _ = make(LEGACY_TEST_RULES)
    actor.health = 19
    regenerate_health(actor, LEGACY_TEST_RULES, 100_000)
    assert actor.health == 20
    assert regenerate_health(actor, LEGACY_TEST_RULES, 10) == 0
    with pytest.raises(RuleViolation) as info:
        regenerate_health(actor, LEGACY_TEST_RULES, -1)
    assert info.value.code == "time_backwards"


@pytest.mark.feature("FP-036")
def test_property_regeneration_is_monotonic_and_split_invariant() -> None:
    rng = Rng.from_seed(2024)
    for _ in range(200):
        actor, _ = make(LEGACY_TEST_RULES)
        start = rng.randint(0, 19) + rng.randint(0, 99) / 100
        chunks = [rng.randint(0, 600) for _ in range(rng.randint(1, 8))]
        actor.health = start
        whole = actor.model_copy()
        previous = actor.health
        for minutes in chunks:
            regenerate_health(actor, LEGACY_TEST_RULES, minutes)
            assert previous <= actor.health <= 20
            previous = actor.health
        regenerate_health(whole, LEGACY_TEST_RULES, sum(chunks))
        assert actor.health == pytest.approx(whole.health)


@pytest.mark.feature("FP-036")
def test_max_health_gain_adds_and_loss_only_clamps() -> None:
    # Legacy player.status_effect_health_scaling: +4 CON buff, then removal
    actor, _ = make(LEGACY_TEST_RULES)
    actor.health = 10
    buff = [mod("constitution", 4, ModifierSource.STATUS_EFFECT)]
    assert max_health(actor, LEGACY_TEST_RULES, buff) == 24
    reconcile_health(actor, 20, 24)
    assert actor.health == 14
    reconcile_health(actor, 24, 20)
    assert actor.health == 14
    debuff = [mod("constitution", -4, ModifierSource.STATUS_EFFECT)]
    assert max_health(actor, LEGACY_TEST_RULES, debuff) == 16
    reconcile_health(actor, 20, 16)
    assert actor.health == 14
    actor.health = 20
    reconcile_health(actor, 20, 16)
    assert actor.health == 16


@pytest.mark.feature("FP-036")
def test_raising_the_health_attribute_raises_current_health() -> None:
    actor, registry = make(LEGACY_TEST_RULES)
    actor.health = 10
    set_attribute(actor, LEGACY_TEST_RULES, registry, "constitution", 14)
    assert max_health(actor, LEGACY_TEST_RULES) == 24
    assert actor.health == 14
