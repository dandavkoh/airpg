"""Output of the offscreen prompt (NF-14, FP-029; legacy
`prompts/_includes/offscreen-npc-activity-daily.njk`). The changes are ordinary proposals,
validated at the character's location like the player's."""

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.changes import ProposedChange
from app.domain.characters.actor import MAX_GOALS
from app.domain.fields import Text
from app.domain.ids import Id


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OffscreenAction(_Schema):
    actor_id: Id
    summary: Text = Field(description="What they did since they were last seen, 1-3 sentences.")
    goals: list[Text] | None = Field(
        None, max_length=MAX_GOALS, description="Their goals now; null = same."
    )
    travel_to: Id | None = Field(None, description="A known place they set out for; null = stay.")
    changes: list[ProposedChange] = Field(default=[], max_length=5)


class OffscreenPlan(_Schema):
    actions: list[OffscreenAction] = Field(default=[], max_length=5)
