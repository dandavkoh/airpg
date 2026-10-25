"""Attack and NPC-turn plans (FP-095, FP-096; legacy tools `resolveAttack`,
`resolveAreaAttack`, prompt `next-npc-list`). The model names who attacks whom with what;
`app/domain/combat.py` rolls and computes the damage."""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.encounter import AreaPosition, AttackSpec, TargetSpec
from app.domain.fields import Label, Name, Text
from app.domain.ids import Id


class _Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CircumstanceModifier(_Plan):
    amount: int = Field(ge=-10, le=10)  # legacy prompt range; the rules cap it further
    reason: Label


class TargetPlan(_Plan):
    target_id: Id
    effectiveness: int | None = Field(
        None,
        ge=1,
        le=5,
        description="How well the damage type works on this target: 1 immune, 2 resistant, "
        "3 normal, 4 vulnerable, 5 extremely vulnerable; null = normal.",
    )
    position: AreaPosition = Field(
        AreaPosition.CENTER, description="Area attacks only: where the target is."
    )
    defense_skills: list[Name] = Field(
        default=[], max_length=3, description="Skills the target can evade, parry or block with."
    )
    toughness_attribute: Id | None = Field(None, description="Attribute that soaks damage.")
    circumstance_modifiers: list[CircumstanceModifier] = Field(default=[], max_length=5)


class AttackPlan(_Plan):
    attacker_id: Id
    targets: list[TargetPlan] = Field(min_length=1, max_length=8)
    weapon_id: Id | None = Field(None, description="Id of a carried item; null = barehanded.")
    attack_skill: Name | None = None
    damage_attribute: Id | None = Field(None, description="e.g. strength or dexterity.")
    area: bool = Field(False, description="One roll against several targets (a bomb, a spell).")
    circumstance_modifiers: list[CircumstanceModifier] = Field(default=[], max_length=5)

    def spec(self) -> AttackSpec:
        return AttackSpec(
            attacker_id=self.attacker_id,
            targets=[
                TargetSpec(
                    target_id=t.target_id,
                    effectiveness=t.effectiveness,
                    position=t.position,
                    defense_skills=list(t.defense_skills),
                    toughness_attribute=t.toughness_attribute,
                    circumstances=[m.amount for m in t.circumstance_modifiers],
                )
                for t in self.targets
            ],
            weapon_id=self.weapon_id,
            attack_skill=self.attack_skill,
            damage_attribute=self.damage_attribute,
            circumstances=[m.amount for m in self.circumstance_modifiers],
            area=self.area,
        )


class NpcAction(_Plan):
    actor_id: Id
    action: Text = Field(description="What the character does now, 1-2 sentences.")
    spell: Name | None = Field(
        None, description="Exact name of one of this character's own spells cast now, or null."
    )
    attack: AttackPlan | None = None


class NpcTurnPlan(_Plan):
    """Characters who act now, in order; nobody twice."""

    actions: list[NpcAction] = Field(default=[], max_length=8)
    readied_trigger: Id | None = Field(
        None,
        description="Only when the player has a readied action: id of the first character "
        "whose action sets it off, or null when none does.",
    )
