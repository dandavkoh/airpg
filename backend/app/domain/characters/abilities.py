"""Ability selection and editing (FP-034). Source: `server.js` `resolvePlayerMissingAbilityLevels`,
`resolvePlayerAbilitySelectionState`, `applyPlayerAbilitySelection`, config
`player_ability_options_per_level` (6) and `player_abilities_per_level` (3).

Abilities have no level of their own; they grow with their owner. A character of level n owes
`required × n` abilities in all. While some are owed, the next level-up waits for its
selection: the AI offers `options_per_level` new options (never a known or declined name) and
the player picks what is still owed for it, at most `required`; the options not picked are
remembered as declined. A known ability can be edited (name, descriptions, type), added or
forgotten by the player.

Only the levels of the campaign's `LearnSchedule` bring abilities (each level, each nth, the
fibonacci levels 1, 2, 3, 5, 8, ...); on the others nothing is owed and nothing is offered.

A limit (`max_abilities`, 0 = none) caps the player's abilities. At the limit nothing new is
owed, unless `forget` (`forget_to_learn`) is on: then each level-up offers options once more,
and every one picked replaces a known ability the player forgets.
"""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import Ability, Actor
from app.domain.errors import RuleViolation
from app.domain.naming import normalize


class LearnSchedule(BaseModel):
    """Which levels bring abilities: `every` (each `every`-th level: 1 = each, 2 = each second ...)
    or `fibonacci` (levels 1, 2, 3, 5, 8, 13 ...; `every` is ignored)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["every", "fibonacci"] = "every"
    every: int = Field(1, ge=1)

    def level_of(self, n: int) -> int:
        """The level of the n-th (1-based) ability-bringing level-up."""
        if self.kind == "every":
            return n * self.every
        low, high = 1, 2
        for _ in range(n - 1):
            low, high = high, low + high
        return low

    def count(self, level: int) -> int:
        """How many level-ups up to and including `level` bring abilities."""
        if self.kind == "every":
            return level // self.every
        count = 0
        while self.level_of(count + 1) <= level:
            count += 1
        return count

    def is_level(self, level: int) -> bool:
        return self.count(level) > self.count(level - 1)


EVERY_LEVEL = LearnSchedule()


class Selection(BaseModel):
    #: the level-up this selection is for (the abilities themselves have no level)
    level: int
    #: how many to pick
    required: int
    options_per_level: int
    options: list[Ability]
    options_ready: bool
    options_to_generate: int
    #: at the limit: up to `required` may be picked, each for one known ability forgotten
    forget: bool = False


def owed(actor: Actor, required: int, schedule: LearnSchedule = EVERY_LEVEL) -> int:
    """Abilities still missing for the owner's level: `required` per scheduled level in all."""
    return max(0, required * schedule.count(actor.level) - len(actor.abilities))


def selection(
    actor: Actor,
    required: int,
    options_per_level: int,
    limit: int = 0,
    forget: bool = False,
    schedule: LearnSchedule = EVERY_LEVEL,
) -> Selection | None:
    """The pending selection, or None. NPCs never have one (PROG-9)."""
    missing = owed(actor, required, schedule) if not actor.is_npc else 0
    if not missing:
        return None
    room = limit - len(actor.abilities) if limit else missing
    if room > 0:
        level, count, swap = (
            schedule.level_of(len(actor.abilities) // required + 1),
            min(required, missing, room),
            False,
        )
    elif (
        forget
        and actor.level > actor.ability_swap_level
        and schedule.is_level(actor.level)
        and actor.abilities
    ):
        level, count, swap = actor.level, min(required, len(actor.abilities)), True
    else:
        return None
    generated = actor.pending_abilities.get(level, [])
    ready = len(generated) == options_per_level
    return Selection(
        level=level,
        required=count,
        forget=swap,
        options_per_level=options_per_level,
        options=generated if ready else [],
        options_ready=ready,
        options_to_generate=options_per_level,
    )


def excluded_names(actor: Actor) -> list[str]:
    """Names new options must not use: every known and every declined ability (PROG-3)."""
    return [*(a.name for a in actor.abilities), *actor.declined_abilities]


def option_problems(actor: Actor, pending: Selection, options: list[Ability]) -> list[str]:
    taken = {normalize(n) for n in excluded_names(actor)}
    problems = []
    if len(options) != pending.options_to_generate:
        problems.append(f"give exactly {pending.options_to_generate} abilities")
    seen: set[str] = set()
    for option in options:
        key = normalize(option.name)
        if key in taken:
            problems.append(f"{option.name!r} is already known or was declined")
        if key in seen:
            problems.append(f"{option.name!r} is offered twice")
        seen.add(key)
    return problems


def choose(
    actor: Actor,
    required: int,
    options_per_level: int,
    level: int,
    selected: list[str],
    declined: list[str],
    forgotten: Sequence[str] = (),
    limit: int = 0,
    forget: bool = False,
    schedule: LearnSchedule = EVERY_LEVEL,
) -> None:
    """Legacy `applyPlayerAbilitySelection`: atomic, raises before changing anything. At the
    limit (`Selection.forget`) up to `required` are picked, each for one ability in `forgotten`."""
    pending = selection(actor, required, options_per_level, limit, forget, schedule)
    if pending is None:
        raise RuleViolation("nothing_pending", "no ability selection is pending")
    if not pending.options_ready:
        raise RuleViolation("options_missing", "the options for this level are not generated yet")
    if level != pending.level:
        raise RuleViolation("wrong_level", f"choose for level {pending.level} first")
    picked = [normalize(n) for n in selected]
    refused = [normalize(n) for n in declined]
    if len(set(picked)) != len(picked) or len(set(refused)) != len(refused):
        raise RuleViolation("duplicate", "each ability only once")
    known = {normalize(a.name) for a in actor.abilities}
    lost = [normalize(n) for n in forgotten]
    if pending.forget:
        if len(picked) > pending.required or len(lost) != len(picked):
            raise RuleViolation("wrong_count", "forget one known ability for each one picked")
        if len(set(lost)) != len(lost) or any(n not in known for n in lost):
            raise RuleViolation("unknown_ability", "forget known abilities, each once")
    elif lost:
        raise RuleViolation("nothing_to_forget", "the limit is not reached")
    elif len(picked) != pending.required:
        raise RuleViolation("wrong_count", f"choose exactly {pending.required} abilities")
    by_name = {normalize(a.name): a for a in pending.options}
    unknown = [n for n in [*picked, *refused] if n not in by_name]
    if unknown:
        raise RuleViolation("unknown_option", f"not an option: {unknown[0]!r}")
    chosen = [by_name[n] for n in picked]
    dropped = [by_name[n].name for n in by_name if n not in picked]  # PROG-4: the rest is declined
    kept = [a for a in actor.abilities if normalize(a.name) not in lost]
    actor.abilities = sorted([*kept, *chosen], key=lambda a: a.name.lower())
    actor.ability_swap_level = actor.level
    known_declines = {normalize(n) for n in actor.declined_abilities}
    actor.declined_abilities += [n for n in dropped if normalize(n) not in known_declines]
    actor.pending_abilities.pop(level, None)


def edit(actor: Actor, name: str, changed: Ability) -> None:
    """Replaces the known ability `name` (case-insensitive) with `changed`; the new name must
    not be another known ability's. Atomic: raises before changing anything."""
    key = normalize(name)
    index = next((i for i, a in enumerate(actor.abilities) if normalize(a.name) == key), None)
    if index is None:
        raise RuleViolation("unknown_ability", f"no known ability {name!r}")
    others = {normalize(a.name) for i, a in enumerate(actor.abilities) if i != index}
    if normalize(changed.name) in others:
        raise RuleViolation("duplicate", f"{changed.name!r} is already a known ability")
    actor.abilities = [changed if i == index else a for i, a in enumerate(actor.abilities)]


def add(actor: Actor, ability: Ability, limit: int = 0) -> None:
    """The player adds an ability of their own: a new name, within the limit (0 = none)."""
    if normalize(ability.name) in {normalize(a.name) for a in actor.abilities}:
        raise RuleViolation("duplicate", f"{ability.name!r} is already a known ability")
    if limit and len(actor.abilities) >= limit:
        raise RuleViolation("ability_limit", f"at most {limit} abilities")
    actor.abilities = sorted([*actor.abilities, ability], key=lambda a: a.name.lower())


def forget_one(actor: Actor, name: str) -> None:
    """The player forgets one known ability (case-insensitive name)."""
    key = normalize(name)
    kept = [a for a in actor.abilities if normalize(a.name) != key]
    if len(kept) == len(actor.abilities):
        raise RuleViolation("unknown_ability", f"no known ability {name!r}")
    actor.abilities = kept
