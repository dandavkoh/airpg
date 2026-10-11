"""Attribute definitions and modifiers (FP-031). Source: `defs/attributes.yaml`,
`Player.js` `getModifiedAttribute`."""

from enum import StrEnum
from functools import cache
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.domain import defs
from app.domain.ids import Id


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
