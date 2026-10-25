"""Output of the intent prompt: is the action trivial, plausible or implausible, and which check
does it need (legacy `prompts/_includes/plausibility-check.njk`, XML → JSON per ADR-04).

Format only. The domain resolves names and enforces rule bounds (architecture §7.4).
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ai.schemas.combat import AttackPlan, CircumstanceModifier
from app.domain.fields import Label, Minutes, Name, Text
from app.domain.ids import Id
from app.domain.rules.checks import Difficulty


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OpposedCheck(_Schema):
    opponent: Name  # as named in the scene
    skill: Name | None = None
    attribute: Name | None = None


class SkillCheck(_Schema):
    reason: Label
    skill: Name | None  # null when no skill fits (legacy "N/A")
    attribute: Name | None
    difficulty: Difficulty | None = None  # unopposed check
    opposed: OpposedCheck | None = None
    circumstance_modifiers: list[CircumstanceModifier] = Field(default=[], max_length=10)

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        if (self.difficulty is None) == (self.opposed is None):
            raise ValueError("set exactly one of difficulty or opposed")
        return self


class Travel(_Schema):
    """The player sets out through an exit of the current location (legacy travel metadata)."""

    destination_id: Id = Field(description="Id in brackets of the exit's destination.")
    companions: list[Name] = Field(
        default=[], max_length=10, description="Exact names of characters who come along."
    )


class Intent(_Schema):
    reason: Label
    type: Literal["trivial", "plausible", "implausible", "rejected"]
    check: SkillCheck | None = None
    minutes: Minutes = Field(description="Whole in-game minutes the action takes.")
    items_mentioned: list[Name] = Field(default=[], max_length=20)
    abilities_mentioned: list[Name] = Field(default=[], max_length=20)
    travel: Travel | None = None
    spell: Name | None = Field(
        None, description="Exact name of one of the player's spells cast in this action."
    )
    attacks: list[AttackPlan] = Field(
        default=[],
        max_length=4,
        description="The player's own attacks in this action (companions act on their own "
        "turn). Empty when the player does not attack.",
    )
    ambush: bool = Field(
        False,
        description="True when the player attacks from hiding or lies in wait so the targets "
        "may not see it coming (the game rolls stealth against their perception).",
    )
    disengage: bool = Field(
        False,
        description="True when the player carefully withdraws from a fight (no attack this "
        "turn, leaving provokes no opportunity attacks).",
    )
    ready: Text | None = Field(
        None,
        description="Only when the player holds the attacks until something happens: the "
        "trigger in a few words (e.g. 'when the orc charges'). Otherwise null.",
    )
    search: bool = Field(
        False,
        description="True when the player actively searches for hidden people (the game "
        "rolls the perception checks; leave check null for it).",
    )
    question: Text | None = Field(
        None,
        description="Only when the action cannot be resolved without one answer from the "
        "player: the exact question to ask. Otherwise null.",
    )

    @model_validator(mode="after")
    def _check_only_when_plausible(self) -> Self:
        if self.check is not None and self.type != "plausible":
            raise ValueError("only a plausible action has a check")
        return self


class ActionSuggestions(_Schema):
    """FP-015: exactly three actions."""

    actions: list[Text] = Field(min_length=3, max_length=3)
