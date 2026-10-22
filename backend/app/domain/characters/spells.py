"""Learned spells (FP-182). Source: `legacy/modding/ActorActivatableSystem.js`
(`#normalizeRecord`, `getCost`, `activate`): the cost is a formula of the base cost of the
usage, paid from a need bar (mana); too little mana, no spell.

A spell has no level of its own: like an ability it works with the strength of its caster's
current level, so it grows with them. The mana bar does not grow, so by default the cost stays
the usage's base cost; a campaign may scale it with the caster's `level` in its formula."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.domain.errors import RuleViolation
from app.domain.fields import Name, Text
from app.domain.ids import Id
from app.domain.rules.formulas import evaluate


class ManaUsage(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Spell(BaseModel):
    id: Id
    name: Name
    description: Text = Field(min_length=1)
    mana_usage: ManaUsage
    effect_summary: Text = Field(min_length=1)


class SpellText(BaseModel):
    """What the player may change on a learned spell (FP-182); its id stays."""

    name: Name
    description: Text = Field(min_length=1)
    effect_summary: Text = Field(min_length=1)
    mana_usage: ManaUsage


USAGE_RANK = {ManaUsage.LOW: 1, ManaUsage.MEDIUM: 2, ManaUsage.HIGH: 3}


class SpellRules(BaseModel):
    """Legacy defaults of the spells mod (`manaUsageBaseCosts`, `manaCostFormula`)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    base_costs: dict[ManaUsage, float] = {
        ManaUsage.LOW: 10,
        ManaUsage.MEDIUM: 25,
        ManaUsage.HIGH: 50,
    }
    cost_formula: str = "baseCost"
    need_bar: Id = "mana"


def spell_cost(spell: Spell, rules: SpellRules, caster_level: int) -> float:
    """Variables: `baseCost`, `level` (the caster's), `usageRank` (1-3; legacy also `manaUsage`)."""
    rank = USAGE_RANK[spell.mana_usage]
    cost = evaluate(
        rules.cost_formula,
        {
            "baseCost": rules.base_costs[spell.mana_usage],
            "level": caster_level,
            "usageRank": rank,
            "manaUsage": rank,
        },
    )
    if cost <= 0:
        raise RuleViolation("invalid_cost", f"spell cost must be positive, got {cost}")
    return cost
