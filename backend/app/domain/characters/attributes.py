"""Attribute definitions and modifiers (FP-031). Source: `defs/attributes.yaml`,
`Player.js` `getModifiedAttribute`."""

from enum import StrEnum
from functools import cache
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from app.domain import defs
from app.domain.ids import Id

if TYPE_CHECKING:
    from app.domain.rules.dice import Rng


class AttributeDefinition(BaseModel):
    id: Id
    label: str
    abbreviation: str
    description: str
    default: int


@cache
def default_attributes() -> dict[str, AttributeDefinition]:
    raw = defs.load("attributes")
    assert isinstance(raw, dict)
    return {key: AttributeDefinition(id=key, **value) for key, value in raw["attributes"].items()}


class ModifierSource(StrEnum):
    """Every source legacy adds onto a base value."""

    EQUIPMENT = "equipment"
    STATUS_EFFECT = "status_effect"
    LOCATION = "location"
    EQUIPPER_EFFECT = "equipper_effect"


class Modifier(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["attribute", "skill"]
    target: Id
    amount: int
    source: ModifierSource
    origin: str = ""  # name of the item, effect or place it comes from (character sheet)


class Rating(StrEnum):
    """Qualitative attribute rating an AI gives a generated NPC (legacy `NPC_RATING_MAP`)."""

    TERRIBLE = "terrible"
    POOR = "poor"
    BELOW_AVERAGE = "below_average"
    AVERAGE = "average"
    ABOVE_AVERAGE = "above_average"
    EXCELLENT = "excellent"
    LEGENDARY = "legendary"


_RATING_BASE = dict(zip(Rating, (1, 4, 7, 10, 13, 16, 19), strict=True))


def rating_value(rating: Rating, rng: "Rng") -> int:
    """Base ±1, clamped to 1..20, like legacy `mapNpcRatingToValue`."""
    return max(1, min(20, _RATING_BASE[rating] + rng.randint(-1, 1)))
