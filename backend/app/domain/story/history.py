"""Chat history and scene summaries (FP-001 history, FP-02x summaries). Source:
`chatHistory.json`, `SceneSummaies.js` (`serialize`).

The history is the narrative record; diagnostics (tool calls, slop removal, plausibility)
stay as entries with their `kind`, their debug payloads are not kept (docs/data-model.md).
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id
from app.domain.world.time import GameTime

# Longest legacy entry: ~137k characters (a pasted debug dump); narrative is far shorter.
EntryText = Annotated[str, StringConstraints(max_length=250_000)]


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class HistoryEntry(BaseModel):
    """Immutable: the history only grows, and state copies share the entries."""

    model_config = ConfigDict(frozen=True)

    id: Id
    role: Role
    kind: Label | None = None  # legacy `type`: player-action, event-summary, quest-reward ...
    content: EntryText = ""
    summary: Text = ""
    parent_id: Id | None = None
    location_id: Id | None = None
    time: GameTime | None = None
    created_at: datetime | None = None  # real UTC timestamp


class Quote(BaseModel):
    character: Name
    text: Text


class SceneSummary(BaseModel):
    start_entry_id: Id
    end_entry_id: Id
    summary: Text
    details: list[Text] = []
    quotes: list[Quote] = []
