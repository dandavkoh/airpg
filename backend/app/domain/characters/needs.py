"""Need bars (FP-039), data-driven from `defs/need_bars.yaml`.

Source: `Player.js` `applyNeedBarChange`, `#resolveNeedBarMagnitudeDelta`,
`#resolveNeedBarAudienceForActor`, `#resolveNeedBarThreshold`, `#applyNeedBarValue`.
"""

from enum import StrEnum
from functools import cache

from pydantic import BaseModel

from app.domain import defs
from app.domain.characters.actor import Actor, check_minutes
from app.domain.errors import RuleViolation
from app.domain.ids import Id

# Legacy fallback when neither the bar nor the global table has a value.
_FRACTIONS = {"small": 0.1, "medium": 0.175, "large": 0.25}


class Direction(StrEnum):
    INCREASE = "increase"
    DECREASE = "decrease"


class Magnitude(StrEnum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    ALL = "all"


class Threshold(BaseModel):
    value: float
    name: str
    sentence: str
    effect: str


class NeedBarDefinition(BaseModel):
    id: Id
    name: str
    description: str = ""
    min: float = 0
    max: float = 100
    initial: float | None = None
    change_per_minute: float = 0
    player: bool = False
    party: bool = False
    non_party: bool = False
    hide_increase_to_max: bool = False
    need_values: dict[Direction, dict[Magnitude, float]] = {}
    thresholds: list[Threshold] = []
    # what moves the bar, for the change extraction (legacy need-bar definitions)
    small_increase: list[str] = []
    medium_increase: list[str] = []
    large_increase: list[str] = []
    fill_completely: list[str] = []
    small_decrease: list[str] = []
    medium_decrease: list[str] = []
    large_decrease: list[str] = []
    empty_completely: list[str] = []


class NeedBarSet(BaseModel):
    bars: dict[Id, NeedBarDefinition]
    need_values: dict[Direction, dict[Magnitude, float]] = {}


@cache
def default_need_bars() -> NeedBarSet:
    raw = defs.load("need_bars")
    assert isinstance(raw, dict)
    bars = {}
    for key, cfg in raw["need_bars"].items():
        thresholds = [
            Threshold(value=float(v), **t) for v, t in (cfg.get("effect_thresholds") or {}).items()
        ]
        known = NeedBarDefinition.model_fields.keys() - {"id", "thresholds"}
        bars[key] = NeedBarDefinition(
            id=key, thresholds=thresholds, **{k: v for k, v in cfg.items() if k in known}
        )
    return NeedBarSet(bars=bars, need_values=raw.get("need_values") or {})


def is_active(bar: NeedBarDefinition, actor: Actor, *, in_party: bool, was_in_party: bool) -> bool:
    """Players use player bars. NPCs use party bars while in (or after having been in) the
    player's party and non-party bars while outside it."""
    if not actor.is_npc:
        return bar.player
    return (bar.party and (in_party or was_in_party)) or (bar.non_party and not in_party)


def init_need_bars(actor: Actor, needs: NeedBarSet) -> None:
    """Store every bar an actor of this kind can have, at its initial value (default max)."""
    for bar in needs.bars.values():
        storable = (bar.party or bar.non_party) if actor.is_npc else bar.player
        if storable and bar.id not in actor.need_bars:
            actor.need_bars[bar.id] = bar.max if bar.initial is None else bar.initial


def threshold(bar: NeedBarDefinition, value: float) -> Threshold | None:
    """The highest threshold at or below the value."""
    return max((t for t in bar.thresholds if value >= t.value), key=lambda t: t.value, default=None)


def _clamp(bar: NeedBarDefinition, value: float) -> float:
    return min(bar.max, max(bar.min, value))


def magnitude_delta(needs: NeedBarSet, bar: NeedBarDefinition, d: Direction, m: Magnitude) -> float:
    for table in (bar.need_values, needs.need_values):
        value = table.get(d, {}).get(m)
        if value is not None and value > 0:
            return value
    return max(1.0, bar.max - bar.min) * _FRACTIONS[m]


class NeedChange(BaseModel):
    bar: Id
    previous: float
    value: float
    hidden_from_history: bool


def apply_need_change(
    actor: Actor,
    needs: NeedBarSet,
    bar_id: str,
    direction: Direction,
    magnitude: Magnitude,
    *,
    in_party: bool = False,
    was_in_party: bool = False,
) -> NeedChange:
    """Changes come only in steps small/medium/large or `all` (to max or min)."""
    bar = needs.bars.get(bar_id)
    if bar is None or bar_id not in actor.need_bars:
        raise RuleViolation("unknown_need_bar", f"{actor.id} has no need bar {bar_id!r}")
    if not is_active(bar, actor, in_party=in_party, was_in_party=was_in_party):
        raise RuleViolation("inactive_need_bar", f"need bar {bar_id!r} is inactive for {actor.id}")
    previous = actor.need_bars[bar_id]
    if magnitude is Magnitude.ALL:
        value = bar.max if direction is Direction.INCREASE else bar.min
    else:
        delta = magnitude_delta(needs, bar, direction, magnitude)
        value = previous + (delta if direction is Direction.INCREASE else -delta)
    actor.need_bars[bar_id] = _clamp(bar, value)
    return NeedChange(
        bar=bar_id,
        previous=previous,
        value=actor.need_bars[bar_id],
        hidden_from_history=bar.hide_increase_to_max
        and direction is Direction.INCREASE
        and magnitude is Magnitude.ALL,
    )


def tick_need_bars(
    actor: Actor,
    needs: NeedBarSet,
    minutes: int,
    *,
    in_party: bool = False,
    was_in_party: bool = False,
) -> None:
    """Every active bar moves by `change_per_minute * minutes`, clamped."""
    # ponytail: `relative_to_level` is false for every shipped bar and not implemented
    check_minutes(minutes)
    for bar_id, value in actor.need_bars.items():
        bar = needs.bars.get(bar_id)
        if bar and is_active(bar, actor, in_party=in_party, was_in_party=was_in_party):
            actor.need_bars[bar_id] = _clamp(bar, value + bar.change_per_minute * minutes)


def shift_need_bar(actor: Actor, needs: NeedBarSet, bar_id: str, delta: float) -> None:
    """Raw per-minute delta from a status effect; unknown or unstored bars are ignored."""
    bar = needs.bars.get(bar_id)
    if bar and bar_id in actor.need_bars:
        actor.need_bars[bar_id] = _clamp(bar, actor.need_bars[bar_id] + delta)
