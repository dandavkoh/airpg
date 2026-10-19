"""Factions (FP-092). Source: `Faction.js` (`toJSON`)."""

from pydantic import BaseModel, Field

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id


class FactionAsset(BaseModel):
    name: Name
    type: Label = ""
    description: Text = ""


class FactionRelation(BaseModel):
    status: Label  # allied, hostile, ... (free AI vocabulary in legacy)
    notes: Text = ""


class ReputationTier(BaseModel):
    threshold: int
    label: Name
    perks: list[Text] = []
    penalties: list[Text] = []


class Faction(BaseModel):
    id: Id
    name: Name
    description: Text = ""
    short_description: Text = ""
    home_region: Label = ""  # a region *name*: the home region may not exist yet
    violence_level: int = Field(1, ge=0)
    tags: list[Label] = []
    goals: list[Text] = []
    assets: list[FactionAsset] = []
    relations: dict[Id, FactionRelation] = {}  # other faction id -> relation
    reputation_tiers: list[ReputationTier] = []
    image_id: Id | None = None


def reached_tier(tiers: list[ReputationTier], standing: int) -> str:
    """Label of the highest tier whose threshold the standing reaches; "" below every tier."""
    reached = [t for t in sorted(tiers, key=lambda t: t.threshold) if standing >= t.threshold]
    return reached[-1].label if reached else ""
