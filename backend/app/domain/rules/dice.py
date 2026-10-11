"""Seeded RNG with serializable state and dice notation (TI-04, ADR-13).

Legacy `nunjucks_dice.js` used `Math.random` and never its seed. Here every roll draws
from an explicit `Rng` that is stored with the campaign, so results are reproducible.
"""

import re

from pydantic import BaseModel, Field

_MASK = (1 << 64) - 1
_MAX_DICE = 100
_MAX_SIDES = 1000
_NOTATION = re.compile(r"^(\d*)d(\d+)(?:(kh|kl|dh|dl)(\d+))?\s*(?:([+-])\s*(\d+))?$")


class DiceError(ValueError):
    """Invalid dice notation."""


class Rng(BaseModel):
    """SplitMix64: tiny, fast, statistically sound, and the whole state is one integer."""

    state: int = Field(ge=0, le=_MASK)

    @classmethod
    def from_seed(cls, seed: int) -> "Rng":
        return cls(state=seed & _MASK)

    def _next(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & _MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def randint(self, low: int, high: int) -> int:
        """Uniform integer in [low, high] without modulo bias (rejection sampling)."""
        span = high - low + 1
        if not 1 <= span <= 1 << 64:
            raise ValueError(f"range {low}..{high} must hold 1..2^64 values")
        limit = (1 << 64) - (1 << 64) % span
        while (value := self._next()) >= limit:
            pass
        return low + value % span


class DiceRoll(BaseModel):
    """One logged roll: every die, the kept dice, the modifier and the total."""

    notation: str
    rolls: list[int]
    kept: list[int]
    modifier: int
    total: int


def roll(notation: str, rng: Rng) -> DiceRoll:
    """Roll `[N]dS[kh|kl|dh|dl K][+/-M]`, e.g. `1d20`, `4d6dl1`, `2d8+3`."""
    # ponytail: no reroll/exploding/adv syntax from legacy; add when a template needs it
    match = _NOTATION.match(notation.strip().lower())
    if not match:
        raise DiceError(f"bad dice notation {notation!r}")
    count_raw, sides_raw, keep_type, keep_raw, sign, mod_raw = match.groups()
    count = int(count_raw) if count_raw else 1
    sides = int(sides_raw)
    if not 1 <= count <= _MAX_DICE or not 1 <= sides <= _MAX_SIDES:
        raise DiceError(f"dice out of bounds in {notation!r}")
    rolls = [rng.randint(1, sides) for _ in range(count)]
    kept = list(rolls)
    if keep_type:
        n = int(keep_raw)
        if not 0 < n <= count:
            raise DiceError(f"cannot keep/drop {n} of {count} dice")
        ordered = sorted(rolls, reverse=keep_type in ("kh", "dl"))
        kept = ordered[:n] if keep_type in ("kh", "kl") else ordered[: count - n]
    modifier = int(mod_raw) * (-1 if sign == "-" else 1) if mod_raw else 0
    return DiceRoll(
        notation=notation, rolls=rolls, kept=kept, modifier=modifier, total=sum(kept) + modifier
    )
