"""Campaign rules (architecture §7.4): every bound an AI proposal is checked against.

Start values; per-campaign editing follows with FP-105. Until then every campaign uses the
defaults, so the rules are not persisted (no format change).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import CharacterRules
from app.domain.rules.checks import CheckRules


class CampaignRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    character: CharacterRules = CharacterRules()
    checks: CheckRules = CheckRules()
    max_minutes_per_turn: int = Field(1440, ge=0)  # one game day
    max_travel_minutes: int = Field(7 * 1440, ge=0)
    max_status_minutes: int = Field(30 * 1440, ge=1)
    max_currency_change: int = Field(10_000, ge=0)
    max_item_quantity: int = Field(100, ge=1)
    max_new_entities_per_turn: int = Field(10, ge=0)  # things, NPCs, locations, quests
