"""Passing game time for one actor, in legacy order (`applyStatusEffectNeedBarsToAll`):
health regeneration, need-bar rates, then status effects (their per-minute deltas for the
minutes they were active, then expiry)."""

from collections.abc import Sequence

from app.domain.characters.actor import (
    Actor,
    CharacterRules,
    change_health,
    check_minutes,
    max_health,
    reconcile_health,
    regenerate_health,
)
from app.domain.characters.attributes import Modifier
from app.domain.characters.needs import NeedBarSet, shift_need_bar, tick_need_bars


def advance_time(
    actor: Actor,
    rules: CharacterRules,
    needs: NeedBarSet,
    minutes: int,
    *,
    in_party: bool = False,
    was_in_party: bool = False,
    modifiers: Sequence[Modifier] = (),
) -> list[str]:
    """Advance `minutes` (never negative). Returns the ids of expired status effects."""
    check_minutes(minutes)
    regenerate_health(actor, rules, minutes, modifiers)
    tick_need_bars(actor, needs, minutes, in_party=in_party, was_in_party=was_in_party)
    expired: list[str] = []
    for effect in actor.status_effects:
        active = (
            minutes if effect.remaining_minutes is None else min(minutes, effect.remaining_minutes)
        )
        for entry in effect.need_bars:
            if entry.bar == "health":
                change_health(actor, rules, entry.delta * active, modifiers)
            else:
                shift_need_bar(actor, needs, entry.bar, entry.delta * active)
        if effect.remaining_minutes is not None:
            if effect.remaining_minutes <= minutes:
                expired.append(effect.id)
            else:
                effect.remaining_minutes -= minutes
    if expired:
        old_max = max_health(actor, rules, modifiers)
        actor.status_effects = [e for e in actor.status_effects if e.id not in expired]
        reconcile_health(actor, old_max, max_health(actor, rules, modifiers))
    return expired
