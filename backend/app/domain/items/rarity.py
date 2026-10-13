"""Item rarity by seeded RNG (FP-080). Source: `defs/rarities.yaml` (`prevalence` weights).

Legacy let the model pick the rarity; here it is rolled, so loot is reproducible per seed.
"""

from functools import cache

from pydantic import BaseModel

from app.domain import defs
from app.domain.ids import Id
from app.domain.rules.dice import Rng


class Rarity(BaseModel):
    id: Id
    label: str
    prevalence: int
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
