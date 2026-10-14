"""Random events (FP-018). Source: `api.js` `maybeTriggerRandomEvent`, `pickRandomEventSeed`,
config `random_event_frequency`, `random_events/*.txt`.

One roll of 1..100 (divided by the multiplier) walks the cumulative chances in legacy order:
location, region, rare, common, party. Location and region seeds are used up when drawn.
BUG-09: legacy returned early when the current region had no seeds, which also blocked the
global pools; here an empty pool only removes its own option.
"""

from enum import StrEnum
from functools import cache

from pydantic import BaseModel, ConfigDict, Field

from app.domain import defs
from app.domain.fields import Text
from app.domain.rules.dice import Rng


class Pool(StrEnum):
    LOCATION = "location"
    REGION = "region"
    RARE = "rare"
    COMMON = "common"
    PARTY = "party"


class RandomEventRules(BaseModel):
    """Chances as fractions of 1 (legacy `random_event_frequency`; party is off there too)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    location: float = Field(0.05, ge=0, le=1)
    region: float = Field(0.05, ge=0, le=1)
    rare: float = Field(0.01, ge=0, le=1)
    common: float = Field(0.05, ge=0, le=1)
    party: float = Field(0.0, ge=0, le=1)
    multiplier: float = Field(1.0, gt=0)


class Seed(BaseModel):
    pool: Pool
    text: Text


@cache
def file_seeds() -> dict[str, list[str]]:
    raw = defs.load("random_events")
    assert isinstance(raw, dict)
    return {str(k): [str(line) for line in v] for k, v in raw.items()}


def pick(
    rules: RandomEventRules,
    rng: Rng,
    *,
    location_seeds: list[str],
    region_seeds: list[str],
    has_party: bool,
    force: Pool | None = None,
) -> Seed | None:
    """The drawn seed, or None. Uses the RNG only when an option exists (reproducible)."""
    available = {
        Pool.LOCATION: location_seeds,
        Pool.REGION: region_seeds,
        Pool.RARE: file_seeds()["rare"],
        Pool.COMMON: file_seeds()["common"],
        Pool.PARTY: file_seeds()["party"] if has_party else [],
    }
    if force is not None:
        forced = available[force]
        return Seed(pool=force, text=forced[rng.randint(0, len(forced) - 1)]) if forced else None
    if not rules.enabled:
        return None
    options = [
        (p, getattr(rules, p.value) * 100) for p in Pool if available[p] and getattr(rules, p.value)
    ]
    if not options:
        return None
    roll, cumulative = rng.randint(1, 100) / rules.multiplier, 0.0
    for pool, chance in options:
        cumulative += chance
        if roll <= cumulative:
            seeds = available[pool]
            return Seed(pool=pool, text=seeds[rng.randint(0, len(seeds) - 1)])
    return None
