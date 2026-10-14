"""Attack roll and damage (FP-095, formulas only). Source: `api.js` `computeAttackOutcome`
(~21560-21790), `resolveWeaponData`, `resolveDamageEffectivenessMultiplier`.

Attribute modifiers come from the single bonus formula (BUG-02); circumstance modifiers and
die overrides are bounded like checks (BUG-05).
"""

import math
from collections.abc import Sequence
from functools import cache

from pydantic import BaseModel, ConfigDict

from app.domain import defs
from app.domain.errors import RuleViolation
from app.domain.rules.checks import bounded_circumstance, roll_d20
from app.domain.rules.dice import Rng


class CombatRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    base_weapon_damage: float = 5
    barehanded_rating: float = 0.5
    defense_cap_over_level: int = 5
    max_circumstance_entry: int = 5
    max_circumstance_total: int = 10
    effectiveness_multipliers: dict[int, float] = {1: 0, 2: 0.5, 3: 1, 4: 2, 5: 3}


@cache
def rarity_damage_multiplier(rarity: str) -> float:
    raw = defs.load("rarities")
    assert isinstance(raw, dict)
    if rarity not in raw["rarities"]:
        raise RuleViolation("unknown_rarity", f"unknown rarity {rarity!r}")
    return float(raw["rarities"][rarity]["damage_multiplier"])


def weapon_base_damage(rules: CombatRules, weapon_level: int, rating: float) -> float:
    """`base_weapon_damage + max(1, weapon level) * rating` (rarity multiplier, 0.5 barehanded)."""
    return rules.base_weapon_damage + max(1, weapon_level) * rating


class DefenseOption(BaseModel):
    """A defender skill value. Evade/deflect (and the fallback) add half the defender level;
    a dedicated defense skill does not."""

    value: int
    level_bonus: bool


class AttackResult(BaseModel):
    die: int
    hit_total: int
    hit_dc: int
    defense: int
    hit: bool
    hit_degree: float
    damage: float
    remaining_health: float | None
    defeated: bool


def _js_round(value: float) -> int:
    return math.floor(value + 0.5)


def resolve_attack(
    rules: CombatRules,
    rng: Rng,
    *,
    attacker_level: int,
    attack_skill: int,
    attack_attribute_modifier: int,
    damage_attribute_modifier: int,
    weapon_damage: float,
    defender_level: int,
    defenses: Sequence[DefenseOption] = (),
    toughness_modifier: int = 0,
    circumstances: Sequence[int] = (),
    effectiveness: int | None = None,
    defender_health: float | None = None,
    die: int | None = None,
    position_modifier: int = 0,
) -> AttackResult:
    """Hit: `d20 + skill + ceil(level/2) + attribute mod + circumstances` vs
    `10 + defender level + min(best defense, defender level + 5)`.
    Damage on hit: `1 + round(weapon * min(0.75 + degree/4, 2) + damage mod + ceil(level/2))
    - toughness`, at least 0, then times the effectiveness multiplier (x0.5 rounds up)."""
    circumstance = bounded_circumstance(
        circumstances, rules.max_circumstance_entry, rules.max_circumstance_total
    )
    if effectiveness is not None and effectiveness not in rules.effectiveness_multipliers:
        raise RuleViolation("effectiveness_out_of_range", f"effectiveness {effectiveness} unknown")
    die = roll_d20(rng, die)
    level_bonus = math.ceil(attacker_level / 2) if attacker_level > 0 else 0
    defense_bonus = defender_level // 2 if defender_level > 0 else 0
    best = max((d.value + (defense_bonus if d.level_bonus else 0) for d in defenses), default=0)
    defense = min(max(best, 0), defender_level + rules.defense_cap_over_level)
    hit_dc = 10 + defender_level + defense
    hit_total = (
        die + attack_skill + level_bonus + attack_attribute_modifier + circumstance
    ) + position_modifier  # area position: a rule value, outside the circumstance bound
    degree = (hit_total - hit_dc) / 5
    hit = hit_total >= hit_dc
    damage = 0.0
    if hit:
        multiplier = min(0.75 + degree / 4, 2)
        raw = weapon_damage * multiplier + damage_attribute_modifier + level_bonus
        damage = float(max(0, 1 + _js_round(raw) - toughness_modifier))
        if damage > 0 and effectiveness is not None:
            factor = rules.effectiveness_multipliers[effectiveness]
            damage = math.ceil(damage * factor) if factor == 0.5 else damage * factor
    remaining = None if defender_health is None else max(0.0, defender_health - damage)
    return AttackResult(
        die=die,
        hit_total=hit_total,
        hit_dc=hit_dc,
        defense=defense,
        hit=hit,
        hit_degree=round(degree, 2),
        damage=damage,
        remaining_health=remaining,
        defeated=defender_health is not None and damage > 0 and defender_health - damage <= 0,
    )
