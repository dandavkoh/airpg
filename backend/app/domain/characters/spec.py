"""The player's character choices (FP-047); also the character template of a start profile
(legacy `new-game-settings/*/settings.json`: name, description, class, race, attributes,
skills)."""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id


class CharacterSpec(BaseModel):
    """Attributes and skills are target values, spent from the point pools (BUG-07)."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    description: Text = ""
    class_name: Label = ""
    race: Label = ""
    gender: Label = ""
    attributes: dict[Id, int] = Field(default={}, max_length=20)
    skills: dict[Id, int] = Field(default={}, max_length=100)
