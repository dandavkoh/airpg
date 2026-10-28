"""Outputs of background prompts (FP-023, FP-079; legacy `SceneSummaies.js` prompts,
`prompts/short-description.xml.njk`)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.generation import (
    MAX_NPC_ABILITIES,
    MAX_NPC_SPELLS,
    POWERS,
    AbilityPlan,
    SpellPlan,
    StartMemories,
    ThingPlan,
)
from app.domain.characters.actor import MAX_GOALS
from app.domain.characters.attributes import Rating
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


class NpcDetail(_Schema):
    """B8-09: what a generated NPC has and an `npc_appear` sketch lacks (legacy NPC generator
    after `npc_appear`)."""

    actor_id: Id
    class_name: Label = ""
    race: Label = ""
    gender: Label = ""
    attributes: dict[str, Rating] = Field(default={}, description="Attribute id -> rating.")
    goals: list[Text] = Field(default=[], max_length=MAX_GOALS)
    memories: StartMemories = []
    currency: int = Field(0, ge=0, le=10_000)
    items: list[ThingPlan] = Field(default=[], max_length=4, description="What they carry.")
    abilities: list[AbilityPlan] = Field(
        default=[], max_length=MAX_NPC_ABILITIES, description=f"Talents and techniques {POWERS}."
    )
    spells: list[SpellPlan] = Field(
        default=[],
        max_length=MAX_NPC_SPELLS,
        description=f"Only for a character who works magic; spells {POWERS}.",
    )


class NpcDetails(_Schema):
    npcs: list[NpcDetail] = Field(max_length=5)
