"""Outputs of background prompts (FP-023, FP-079; legacy `SceneSummaies.js` prompts,
`prompts/short-description.xml.njk`)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.fields import Label, Name, Text
from app.domain.ids import Id


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QuotePlan(_Schema):
    character: Name
    text: Text


class ScenePlan(_Schema):
    summary: Text = Field(description="What happened, a few sentences, past tense.")
    details: list[Text] = Field(default=[], max_length=5, description="Facts worth keeping.")
    quotes: list[QuotePlan] = Field(default=[], max_length=3, description="Memorable lines.")


class ShortDescription(_Schema):
    kind: Literal["actor", "location", "thing"]
    id: Id
    short_description: Text = Field(description="One short sentence, 5-12 words.")


class ShortDescriptions(_Schema):
    items: list[ShortDescription] = Field(max_length=10)


class PlotPlan(_Schema):
    """FP-024: plot summary, expander and tonal scale in one answer."""

    summary: Text = Field(description="The story so far and where it is heading, briefly.")
    upcoming: list[Text] = Field(
        default=[], max_length=5, description="Possible next developments, one sentence each."
    )
    tone: dict[Label, int] = Field(
        default={}, description="Tonal scale axis id -> current level 1-5."
    )


class MysteryCleanup(_Schema):
    """FP-093: mysteries the story has answered meanwhile."""

    resolved: list[Id] = Field(default=[], max_length=20, description="Ids of solved mysteries.")
