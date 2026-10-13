"""Output of the intent prompt: is the action trivial, plausible or implausible, and which check
does it need (legacy `prompts/_includes/plausibility-check.njk`, XML → JSON per ADR-04).

Format only. The domain resolves names and enforces rule bounds (architecture §7.4).
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.fields import Label, Minutes, Name
from app.domain.ids import Id
from app.domain.rules.checks import Difficulty


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CircumstanceModifier(_Schema):
    amount: int = Field(ge=-10, le=10)  # legacy prompt range; CheckRules caps it further
    reason: Label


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

    @model_validator(mode="after")
    def _check_only_when_plausible(self) -> Self:
        if self.check is not None and self.type != "plausible":
            raise ValueError("only a plausible action has a check")
        return self
