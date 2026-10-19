"""Item rarity by seeded RNG (FP-080). Source: `defs/rarities.yaml` (`prevalence` weights),
`Thing.getMaxAttributeBonus`, `server.js` `scaleAttributeBonusesForItem`.

Legacy let the model pick the rarity; here it is rolled, so loot is reproducible per seed. The
model proposes raw attribute bonuses from -4 to +4; rarity and level scale them like legacy.
"""

import math
from collections.abc import Mapping
from functools import cache

from pydantic import BaseModel

from app.domain import defs
from app.domain.ids import Id
from app.domain.naming import normalize
from app.domain.rules.dice import Rng


class Rarity(BaseModel):
    id: Id
    label: str
    prevalence: int
    attribute_multiplier: float = 1
    attribute_bonus: int = 0
    bonus_count: tuple[int, int] = (0, 6)  # how many attribute bonuses, min and max
    description: str = ""


@cache
def rarities() -> dict[str, Rarity]:
    raw = defs.load("rarities")
    assert isinstance(raw, dict)
    return {
        key: Rarity(id=key, **{k: v for k, v in value.items() if k in Rarity.model_fields})
        for key, value in raw["rarities"].items()
    }


def roll_rarity(rng: Rng) -> Rarity:
    """Weighted by prevalence."""
    table = list(rarities().values())
    roll = rng.randint(1, sum(r.prevalence for r in table))
    for rarity in table:
        roll -= rarity.prevalence
        if roll <= 0:
            return rarity
    raise AssertionError("unreachable")  # pragma: no cover


def rarity_of(label: str | None) -> Rarity:
    """By key or label; a missing or unknown one counts as common (legacy fallback)."""
    key = normalize(label or "")
    table = rarities()
    return next((r for k, r in table.items() if key in (k, normalize(r.label))), table["common"])


def _away_from_zero(value: float) -> int:
    """Legacy `Utils.roundAwayFromZero`."""
    return math.ceil(value) if value > 0 else math.floor(value)


def max_attribute_bonus(rarity: str | None, level: int) -> int:
    """`(4 + level) * 0.5 * attribute_multiplier + attribute_bonus`, away from zero."""
    r = rarity_of(rarity)
    return _away_from_zero((4 + max(level, 1)) * (0.5 * r.attribute_multiplier) + r.attribute_bonus)


def scale_attribute_bonuses(
    raw: Mapping[str, int], rarity: str | None, level: int, rng: Rng | None = None
) -> dict[str, int]:
    """Raw -4..4 per attribute -> `max * raw / 4`, away from zero; zeros are dropped. Rarer
    items keep more of them: the first N in the model's order (most fitting first), N rolled
    within the rarity's `bonus_count` (its maximum without an RNG)."""
    low, high = rarity_of(rarity).bonus_count
    kept = list(raw.items())[: rng.randint(low, high) if rng else high]
    top = max_attribute_bonus(rarity, level)
    scaled = {a: _away_from_zero(top * v / 4) for a, v in kept}
    return {a: v for a, v in scaled.items() if v}
