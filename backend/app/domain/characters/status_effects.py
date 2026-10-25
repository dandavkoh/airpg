"""Status effects (FP-038). Source: `StatusEffect.js`, `status_effect_list.js`,
`Player.js` `applyStatusEffectNeedBarsToAll`.

Durations are whole game minutes; `None` means permanent (legacy `-1`/`continuous`).
Need-bar deltas are per minute, like legacy.
"""

from pydantic import BaseModel, Field

from app.domain.characters.attributes import Modifier, ModifierSource
from app.domain.ids import Id


class EffectModifier(BaseModel):
    target: Id
    amount: int


class NeedBarDelta(BaseModel):
    """Per-minute change; `bar="health"` changes health instead of a need bar."""

    bar: Id
    delta: float


class StatusText(BaseModel):
    """What the player may write on a status effect of their own; modifiers and need-bar
    deltas stay as they are (an effect the player creates has none)."""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    remaining_minutes: int | None = Field(default=None, ge=1, le=3650 * 1440)


class StatusEffect(BaseModel):
    id: Id
    name: str = Field(max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    attributes: list[EffectModifier] = []
    skills: list[EffectModifier] = []
    need_bars: list[NeedBarDelta] = []
    remaining_minutes: int | None = Field(default=None, ge=1)

    def modifiers(self) -> list[Modifier]:
        source = ModifierSource.STATUS_EFFECT
        return [
            Modifier(
                kind="attribute", target=m.target, amount=m.amount, source=source, origin=self.name
            )
            for m in self.attributes
        ] + [
            Modifier(
                kind="skill", target=m.target, amount=m.amount, source=source, origin=self.name
            )
            for m in self.skills
        ]
