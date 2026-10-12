"""Scheduled events (FP-072). Source: `ScheduledEvent.js` (`toJSON`)."""

from enum import StrEnum

from pydantic import BaseModel

from app.domain.fields import Text
from app.domain.ids import Id
from app.domain.world.time import GameTime


class EventStatus(StrEnum):
    PENDING = "pending"
    RESOLVED = "resolved"
    SKIPPED = "skipped"


class ScheduledEvent(BaseModel):
    id: Id
    event: Text
    location_id: Id | None = None
    region_id: Id | None = None
    due: GameTime
    created: GameTime
    status: EventStatus = EventStatus.PENDING
    resolution_summary: Text = ""
    player_prose: Text = ""
    resolved: GameTime | None = None
