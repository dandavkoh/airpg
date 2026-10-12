"""Learned spells (FP-182, data part). Source: `legacy/modding/ActorActivatableSystem.js`
`#normalizeRecord`. Cost formula and casting follow with the spell rules (B6)."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.fields import Level, Name, Text
from app.domain.ids import Id


class ManaUsage(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Spell(BaseModel):
    id: Id
    name: Name
    description: Text = Field(min_length=1)
    level: Level = 1
    mana_usage: ManaUsage
    effect_summary: Text = Field(min_length=1)
