"""Dispositions toward another actor (FP-040). Source: `defs/dispositions.yaml`,
`Player.js` `#loadDispositionDefinitions`, `Events.js` `disposition_check`,
`DispositionHostility.js`, config `dispositions.first_impression_multiplier`.

A change moves one axis by `typical_step` (the AI only names direction and axis). The first
change toward someone the NPC has no feelings about yet counts `first_impression_multiplier`
times. Hostility follows from the dispositions alone: at or below an axis' hostile threshold.
"""

from enum import StrEnum
from functools import cache

from pydantic import BaseModel

from app.domain import defs
from app.domain.characters.actor import Actor
from app.domain.errors import RuleViolation

FIRST_IMPRESSION_MULTIPLIER = 3  # legacy config.default.yaml


class Direction(StrEnum):
    INCREASE = "increase"
    DECREASE = "decrease"


class DispositionType(BaseModel):
    key: str
    description: str = ""
    hostile_threshold: int | None = None
    thresholds: list[tuple[int, str]] = []  # (minimum value, label), ascending


class Dispositions(BaseModel):
    min: int
    max: int
    typical_step: int
    big_step: int
    types: dict[str, DispositionType]


@cache
def dispositions() -> Dispositions:
    raw = defs.load("dispositions")
    assert isinstance(raw, dict)
    types = {}
    for key, conf in raw["dispositions"].items():
        thresholds = sorted(
            (int(t), str(label))
            for t, label in conf.get("min_thresholds", {}).items()
            if t != "minimum"
        )
        types[key] = DispositionType(
            key=key,
            description=str(conf.get("description", "")),
            hostile_threshold=conf.get("hostile_threshold"),
            thresholds=thresholds,
        )
    rng = raw["range"]
    return Dispositions(
        min=rng["min"],
        max=rng["max"],
        typical_step=rng["typical_step"],
        big_step=rng["typical_big_step"],
        types=types,
    )


def change(actor: Actor, target_id: str, kind: str, direction: Direction) -> tuple[int, int]:
    """One step on one axis toward `target_id`; returns (before, after)."""
    defs_ = dispositions()
    if kind not in defs_.types:
        raise RuleViolation("unknown_reference", f"unknown disposition type {kind!r}")
    if target_id == actor.id:
        raise RuleViolation("invalid_action", "no disposition toward oneself")
    feelings = actor.dispositions.setdefault(target_id, {})
    step = defs_.typical_step
    if not any(feelings.values()):
        step *= FIRST_IMPRESSION_MULTIPLIER
    before = feelings.get(kind, 0)
    after = max(
        defs_.min, min(defs_.max, before + (step if direction is Direction.INCREASE else -step))
    )
    feelings[kind] = after
    return before, after


def adjust(actor: Actor, target_id: str, kind: str, delta: int) -> tuple[int, int]:
    """A computed change (quest rewards; legacy applies the first impression here too)."""
    defs_ = dispositions()
    if kind not in defs_.types:
        raise RuleViolation("unknown_reference", f"unknown disposition type {kind!r}")
    feelings = actor.dispositions.setdefault(target_id, {})
    if not any(feelings.values()):
        delta *= FIRST_IMPRESSION_MULTIPLIER
    before = feelings.get(kind, 0)
    after = max(defs_.min, min(defs_.max, before + delta))
    feelings[kind] = after
    return before, after


def label(kind: str, value: int) -> str:
    """The threshold label for a value (legacy `min_thresholds`; below all: `minimum`)."""
    raw = defs.load("dispositions")
    assert isinstance(raw, dict)
    conf = raw["dispositions"][kind]["min_thresholds"]
    found = [text for t, text in dispositions().types[kind].thresholds if value >= t]
    return found[-1] if found else str(conf["minimum"])


def hostile_toward(actor: Actor, target_id: str) -> bool:
    """Legacy `isActorDispositionHostile`."""
    feelings = actor.dispositions.get(target_id, {})
    return any(
        t.hostile_threshold is not None and feelings.get(t.key, 0) <= t.hostile_threshold
        for t in dispositions().types.values()
    )


def befriend(actor: Actor, target_id: str) -> None:
    """Legacy `hostile_to_friendly`: no negative feelings left, not hostile any more."""
    feelings = actor.dispositions.setdefault(target_id, {})
    for key in dispositions().types:
        feelings[key] = max(0, feelings.get(key, 0))
    actor.is_hostile = False
