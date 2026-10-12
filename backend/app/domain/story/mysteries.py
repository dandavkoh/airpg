"""Mystery boxes and threads (FP-093). Source: `MysteryBox.js`, `MysteryThread.js`
(`toJSON`). The 28 legacy saves contain none; the model follows the legacy serializers."""

from enum import StrEnum

from pydantic import BaseModel

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id


class Mention(BaseModel):
    name: Name
    context: Text = ""


class MysteryBox(BaseModel):
    id: Id
    name: Name
    keys: list[Label] = []
    text: Text = ""
    resolved: bool = False
    mentions: list[Mention] = []


class ThreadStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CONCLUDED = "concluded"


class MysteryThread(BaseModel):
    id: Id
    name: Name
    status: ThreadStatus = ThreadStatus.INACTIVE
    keys: list[Label] = []
    summary: Text = ""
    constraints: list[Text] = []
    box_ids: list[Id] = []
