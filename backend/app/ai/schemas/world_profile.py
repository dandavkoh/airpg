"""AI drafts for the sections of a world profile (FP-150): format only. Each draft is a patch
of `WorldProfile` fields; factions refer to each other by name and get ids in
`app/ai/proposals.py`. Numbers (starting currency, level, faction count, tonal scale) are not
drafted; they stay with the user."""

from typing import Literal

from pydantic import Field

from app.ai.schemas.generation import FactionPlan, _Plan
from app.domain.fields import Label, LongText, Name, Text

ProfileSection = Literal["general", "story", "player", "factions"]


class GeneralDraft(_Plan):
    name: Name
    description: Text
    theme: Text = Field(description="The story's subject matter.")
    genre: Text
    tone: Text
    difficulty: Label
    magic_level: Text
    tech_level: Text
    starting_location_type: Label = Field(description="village, city, space station, ...")
    currency_name: Label
    currency_name_plural: Label
    currency_notes: Text = ""


class StoryDraft(_Plan):
    writing_style_notes: Text = Field(description="How the narrator writes.")
    context_preamble: Text = Field(description="Background every scene prompt starts with.")
    character_instructions: LongText = Field(description="How to create characters.")
    starting_location_instructions: Text = ""
    custom_slop_words: list[Label] = Field(
        default=[], max_length=40, description="Overused words the narrator must avoid."
    )


class PlayerDraft(_Plan):
    default_player_name: Label
    default_player_description: Text
    available_classes: list[Label] = Field(max_length=30)
    available_races: list[Text] = Field(max_length=30)
    default_skills: list[Name] = Field(default=[], max_length=30)


class FactionsDraft(_Plan):
    factions: list[FactionPlan] = Field(max_length=20)


DRAFTS: dict[str, type[_Plan]] = {
    "general": GeneralDraft,
    "story": StoryDraft,
    "player": PlayerDraft,
    "factions": FactionsDraft,
}
