"""Ability selection and editing (FP-034). Source: `server.js` `resolvePlayerMissingAbilityLevels`,
`resolvePlayerAbilitySelectionState`, `applyPlayerAbilitySelection`, config
`player_ability_options_per_level` (6) and `player_abilities_per_level` (3).

Abilities have no level of their own; they grow with their owner. A character of level n owes
`required × n` abilities in all. While some are owed, the next level-up waits for its
selection: the AI offers `options_per_level` new options (never a known or declined name) and
the player picks what is still owed for it, at most `required`; the options not picked are
remembered as declined. A known ability can be edited (name, descriptions, type).
"""

from pydantic import BaseModel

from app.domain.characters.actor import Ability, Actor
from app.domain.errors import RuleViolation
from app.domain.naming import normalize


class Selection(BaseModel):
    #: the level-up this selection is for (the abilities themselves have no level)
    level: int
    #: how many to pick
    required: int
    options_per_level: int
    options: list[Ability]
    options_ready: bool
    options_to_generate: int


def owed(actor: Actor, required: int) -> int:
    """Abilities still missing for the owner's level: `required` per level in all."""
    return max(0, required * actor.level - len(actor.abilities))


def selection(actor: Actor, required: int, options_per_level: int) -> Selection | None:
    """The pending selection, or None. NPCs never have one (PROG-9)."""
    missing = owed(actor, required) if not actor.is_npc else 0
    if not missing:
        return None
    level = len(actor.abilities) // required + 1
    generated = actor.pending_abilities.get(level, [])
    ready = len(generated) == options_per_level
    return Selection(
        level=level,
        required=min(required, missing),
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
) -> None:
    """Legacy `applyPlayerAbilitySelection`: atomic, raises before changing anything."""
    pending = selection(actor, required, options_per_level)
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
    if len(picked) != pending.required:
        raise RuleViolation("wrong_count", f"choose exactly {pending.required} abilities")
    by_name = {normalize(a.name): a for a in pending.options}
    unknown = [n for n in [*picked, *refused] if n not in by_name]
    if unknown:
        raise RuleViolation("unknown_option", f"not an option: {unknown[0]!r}")
    chosen = [by_name[n] for n in picked]
    dropped = [by_name[n].name for n in by_name if n not in picked]  # PROG-4: the rest is declined
    actor.abilities = sorted([*actor.abilities, *chosen], key=lambda a: a.name.lower())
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
