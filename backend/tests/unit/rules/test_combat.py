from typing import Any

import pytest

from app.domain.errors import RuleViolation
from app.domain.rules.combat import (
    CombatRules,
    DefenseOption,
    rarity_damage_multiplier,
    resolve_attack,
    weapon_base_damage,
)
from app.domain.rules.dice import Rng

RULES = CombatRules()


def attack(**overrides: Any) -> Any:
    values: dict[str, Any] = {
        "attacker_level": 3,
        "attack_skill": 4,
        "attack_attribute_modifier": 1,
        "damage_attribute_modifier": 1,
        "weapon_damage": weapon_base_damage(RULES, 2, 1.0),
        "defender_level": 2,
        "defenses": [
            DefenseOption(value=3, level_bonus=True),
            DefenseOption(value=6, level_bonus=False),
        ],
        "toughness_modifier": 1,
        "die": 15,
    } | overrides
    return resolve_attack(RULES, Rng.from_seed(1), **values)


@pytest.mark.feature("FP-095")
def test_hit_roll_and_damage_follow_the_legacy_formula() -> None:
    result = attack(defender_health=10)
    assert result.defense == 6  # evade 3 + 1 vs. defense skill 6 (no level bonus)
    assert result.hit_dc == 18  # 10 + level 2 + 6
    assert result.hit_total == 22  # 15 + 4 + ceil(3/2) + 1
    assert result.hit and result.hit_degree == 0.8
    # 1 + round(7 * 0.95 + 1 + 2) - 1 = 10
    assert result.damage == 10
    assert (result.remaining_health, result.defeated) == (0, True)


@pytest.mark.feature("FP-095")
def test_miss_deals_no_damage() -> None:
    result = attack(die=10, defender_health=10)
    assert (result.hit, result.damage, result.remaining_health, result.defeated) == (
        False,
        0,
        10,
        False,
    )


@pytest.mark.feature("FP-095")
def test_defense_is_capped_at_defender_level_plus_five() -> None:
    result = attack(defenses=[DefenseOption(value=20, level_bonus=True)])
    assert result.defense == 7


@pytest.mark.feature("FP-095")
@pytest.mark.parametrize(("effectiveness", "damage"), [(1, 0), (2, 5), (3, 10), (4, 20), (5, 30)])
def test_effectiveness_multiplies_damage(effectiveness: int, damage: float) -> None:
    assert attack(effectiveness=effectiveness).damage == damage


@pytest.mark.feature("FP-095")
def test_half_effectiveness_rounds_up() -> None:
    assert attack(toughness_modifier=2, effectiveness=2).damage == 5  # ceil(9 * 0.5)


@pytest.mark.feature("FP-095")
def test_damage_rounds_half_up_like_javascript() -> None:
    result = attack(
        attacker_level=0,
        attack_skill=0,
        attack_attribute_modifier=0,
        damage_attribute_modifier=0,
        weapon_damage=6,
        defender_level=0,
        defenses=[],
        toughness_modifier=0,
        die=10,
    )
    assert result.hit and result.hit_degree == 0
    assert result.damage == 6  # 1 + round(4.5) = 1 + 5


@pytest.mark.feature("FP-095")
def test_damage_multiplier_is_capped_and_toughness_can_absorb_everything() -> None:
    assert attack(attack_skill=40, die=20).damage == 1 + round(7 * 2 + 3) - 1
    assert attack(toughness_modifier=50, effectiveness=5).damage == 0


@pytest.mark.feature("FP-095")
def test_weapon_damage_uses_rarity_and_level() -> None:
    assert weapon_base_damage(RULES, 4, rarity_damage_multiplier("rare")) == 11
    assert weapon_base_damage(RULES, 0, RULES.barehanded_rating) == 5.5
    with pytest.raises(RuleViolation):
        rarity_damage_multiplier("mythic")


@pytest.mark.feature("BUG-05")
@pytest.mark.parametrize(
    "overrides",
    [{"circumstances": [6]}, {"circumstances": [5, 5, 1]}, {"die": 21}, {"effectiveness": 9}],
)
def test_regression_attack_inputs_are_bounded(overrides: dict[str, Any]) -> None:
    with pytest.raises(RuleViolation):
        attack(**overrides)


@pytest.mark.feature("FP-095")
def test_rolled_attack_is_reproducible() -> None:
    a = attack(die=None)
    b = attack(die=None)
    assert a == b and 1 <= a.die <= 20
