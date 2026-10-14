"""Outputs of the event prompts (FP-072, FP-018; legacy `scheduled-event-resolution.njk`,
`random-event.njk`). Legacy let the model call world-mutation tools; here it lists the same
`ProposedChange`s as a turn, validated by `app/ai/proposals.py` at the event's location."""

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.changes import ProposedChange
from app.domain.fields import LongText, Text


class EventResolution(BaseModel):
    """A due scheduled event: did it still make sense, and what happened."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    happened: bool = Field(description="false when the event no longer makes sense.")
    summary: Text = Field("", description="Concise record of what happened (hidden log).")
    prose_for_player: LongText = Field(
        "", description="What the player perceives; only when the player is present."
    )
    changes: list[ProposedChange] = Field(default=[], max_length=20)


class NarratedChanges(BaseModel):
    """Prose plus the changes it describes in one answer (random events, NPC turns)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    prose: LongText = Field(min_length=1, description="The event as story prose.")
    changes: list[ProposedChange] = Field(default=[], max_length=20)
