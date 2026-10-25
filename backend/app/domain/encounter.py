"""Persisted models of a fight: attack specs (what the AI may name) and the initiative order
(FP-095, FP-097; D&D 5e, docs/rules.md §14.1). Models only; the rules are in `combat.py` and
`initiative.py`, so `GameState` and the commands can hold them without import cycles."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.domain.fields import Text
from app.domain.ids import Id
from app.domain.rules.combat import Edge


class AreaPosition(StrEnum):
    CENTER = "center"
    NEAR = "near"
    EDGE = "edge"
    BEHIND_COVER = "behind_cover"
    UNCERTAIN = "uncertain"


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TargetSpec(_Spec):
    target_id: Id
    effectiveness: int | None = Field(None, ge=1, le=5)
    position: AreaPosition = AreaPosition.CENTER  # area attacks only
    defense_skills: list[str] = []
    toughness_attribute: Id | None = None
    circumstances: list[int] = []


class AttackSpec(_Spec):
    attacker_id: Id
    targets: list[TargetSpec] = Field(min_length=1)
    weapon_id: Id | None = None  # None: barehanded or natural weapons
    attack_skill: str | None = None
    damage_attribute: Id | None = None
    circumstances: list[int] = []
    area: bool = False


class Combatant(BaseModel):
    """One place in the initiative order with the roll that earned it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    actor_id: Id
    initiative: int = Field(description="The kept d20 plus the modifier.")
    dice: list[int] = Field(min_length=1, max_length=2, description="Every d20 rolled.")
    modifier: int = Field(description="Attribute modifier of the initiative attribute.")
    edge: Edge | None = None
    score: int = Field(description="The initiative attribute's value; breaks ties.")
    surprised: bool = Field(False, description="Loses its first turn (D&D 2014 surprise).")
    reaction_used: bool = Field(False, description="Regained at the start of its own turn.")


class ReadiedAction(BaseModel):
    """The player's Ready action: held attacks that go off before the trigger's action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trigger: Text = Field(min_length=1)
    attacks: list[AttackSpec] = Field(min_length=1, max_length=4)


class Combat(BaseModel):
    """The running fight: initiative order (highest first) and the current round. Between two
    turns it is always the player's turn; the order is rolled once per fight."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    round: int = Field(1, ge=1)
    order: list[Combatant] = Field(min_length=1)
    readied: ReadiedAction | None = None

    def get(self, actor_id: str) -> Combatant | None:
        return next((c for c in self.order if c.actor_id == actor_id), None)
