"""Outputs of the quest-check and housekeeping prompts (FP-091, FP-014; legacy
`prompts/_includes/{quest-check,housekeeping}.njk`). Both produce ordinary changes that go
through `app/ai/proposals.py`."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.changes import QuestReceived, Relationship, TrackerChange
from app.domain.ids import Id


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QuestStatus(_Schema):
    quest_id: Id
    completed_objective_ids: list[Id] = Field(
        default=[], description="Objectives the recent story completed, only when certain."
    )


class QuestCheck(_Schema):
    quests: list[QuestStatus] = Field(default=[], max_length=30)


Upkeep = Annotated[QuestReceived | TrackerChange | Relationship, Field(discriminator="type")]


class Housekeeping(_Schema):
    changes: list[Upkeep] = Field(default=[], max_length=30)
