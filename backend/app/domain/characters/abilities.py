"""Ability selection per level (FP-034). Source: `server.js` `resolvePlayerMissingAbilityLevels`,
`resolvePlayerAbilitySelectionState`, `applyPlayerAbilitySelection`, config
`player_ability_options_per_level` (6) and `player_abilities_per_level` (3).

Every level up to the player's needs `required` abilities. The lowest level that has fewer
is the pending selection: its existing abilities are preselected options, the AI fills the
rest of the options (never a known or declined name). Submitting chooses exactly `required`;
options not chosen are remembered as declined.
"""

from pydantic import BaseModel

from app.domain.characters.actor import Ability, Actor
from app.domain.errors import RuleViolation
from app.domain.naming import normalize


class Selection(BaseModel):
    level: int
    required: int
    options_per_level: int
    options: list[Ability]  # existing (preselected) first, then generated ones
    preselected: list[str]
    options_ready: bool
    options_to_generate: int


def missing_levels(actor: Actor, required: int) -> list[int]:
    counts: dict[int, int] = {}
    for ability in actor.abilities:
        counts[ability.level] = counts.get(ability.level, 0) + 1
    return [level for level in range(1, actor.level + 1) if counts.get(level, 0) < required]


def selection(actor: Actor, required: int, options_per_level: int) -> Selection | None:
    """The pending selection, or None. NPCs never have one (PROG-9)."""
    levels = missing_levels(actor, required) if not actor.is_npc else []
    if not levels:
        return None
    level = levels[0]
    existing = [a for a in actor.abilities if a.level == level]
    to_generate = max(0, options_per_level - len(existing))
    generated = actor.pending_abilities.get(level, [])
    ready = len(generated) == to_generate
    return Selection(
        level=level,
        required=required,
        options_per_level=options_per_level,
        options=[*existing, *(generated if ready else [])],
        preselected=[a.name for a in existing],
        options_ready=ready,
        options_to_generate=to_generate,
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
    if len(picked) != required:
        raise RuleViolation("wrong_count", f"choose exactly {required} abilities")
    by_name = {normalize(a.name): a for a in pending.options}
    unknown = [n for n in [*picked, *refused] if n not in by_name]
    if unknown:
        raise RuleViolation("unknown_option", f"not an option: {unknown[0]!r}")
    chosen = [by_name[n].model_copy(update={"level": level}) for n in picked]
    dropped = [by_name[n].name for n in by_name if n not in picked]  # PROG-6: replaced = declined
    actor.abilities = sorted(
        [a for a in actor.abilities if a.level != level] + chosen, key=lambda a: (a.level, a.name)
    )
    known_declines = {normalize(n) for n in actor.declined_abilities}
    actor.declined_abilities += [n for n in dropped if normalize(n) not in known_declines]
    actor.pending_abilities.pop(level, None)
