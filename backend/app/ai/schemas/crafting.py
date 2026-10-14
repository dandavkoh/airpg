"""Outputs of the crafting prompts (FP-082, FP-083; legacy `plausibility-check-{craft,salvage,
harvest}.njk`, `craft-success-degree.njk`, `ContainerContentsGeneration.js`). Things are
referenced by the ids shown in the prompt; the domain checks every one of them."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.generation import ThingPlan
from app.ai.schemas.intent import SkillCheck
from app.domain.fields import Label, LongText, Minutes
from app.domain.ids import Id


class _Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CraftCheck(_Plan):
    """Step 1: can it be done at all, and which check decides how well."""

    reason: Label
    type: Literal["plausible", "implausible"]
    check: SkillCheck | None = Field(None, description="Required when plausible; unopposed.")


class CraftedThing(ThingPlan):
    count: int = Field(1, ge=1, le=20)
    rarity: Label | None = Field(None, description="junk, common, uncommon, rare, ...")


class CraftResult(_Plan):
    """Step 2: what the rolled degree produces."""

    consumed_ids: list[Id] = Field(
        default=[], max_length=10, description="Ids of selected inputs used up (one each)."
    )
    created: list[CraftedThing] = Field(default=[], max_length=6)
    minutes: Minutes = Field(description="Whole minutes the attempt takes.")
    prose: LongText = Field(min_length=1, description="What happens, as story prose.")


class ContainerContents(_Plan):
    """Real things for the pending content seeds of a container (exact names and counts)."""

    things: list[CraftedThing] = Field(max_length=20)


class OpenCheck(_Plan):
    """How hard it is to open a locked container the way the player describes."""

    reason: Label
    type: Literal["trivial", "plausible", "implausible"]
    check: SkillCheck | None = None
