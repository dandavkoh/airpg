"""Experience and level-up (FP-035). Source: `Player.js` `addExperience`,
`#scaleExperienceAwardForLevel`, `#processExperienceOverflow`, `levelUp`.

BUG-03: legacy scaled XP twice (once in `Events.js`, again in `addExperience`) and had no
cap. Here an award is capped and scaled exactly once, per recipient.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from app.domain.characters.actor import Actor, CharacterRules, max_health
from app.domain.characters.attributes import Modifier
from app.domain.errors import RuleViolation


class XpAward(BaseModel):
    actor_id: str
    applied: float
    levels_gained: int


def scale_xp(amount: float, level: int) -> float:
    """Gameplay awards are divided by `level / 2` above level 1."""
    return amount / (level / 2) if amount > 0 and level > 1 else amount


def _apply(
    actor: Actor,
    rules: CharacterRules,
    amount: float,
    raw: bool,
    modifiers: Sequence[Modifier],
) -> XpAward:
    applied = amount if raw else scale_xp(amount, actor.level)
    actor.experience = max(0.0, actor.experience + applied)
    gained = 0
    while actor.experience >= rules.xp_threshold and actor.level < rules.max_level:
        excess = actor.experience - rules.xp_threshold
        actor.experience = excess if raw else excess * rules.xp_rollover_multiplier
        actor.level += 1
        gained += 1
    if gained:
        actor.health = max_health(actor, rules, modifiers)  # level-up heals fully
    return XpAward(actor_id=actor.id, applied=applied, levels_gained=gained)


def award_experience(
    actor: Actor,
    rules: CharacterRules,
    amount: float,
    *,
    raw: bool = False,
    party: Sequence[Actor] = (),
    modifiers: Mapping[str, Sequence[Modifier]] | None = None,
    capped: bool = True,
) -> list[XpAward]:
    """Gameplay award (capped at `max_xp_per_event`, scaled by level) or raw GM award.

    `capped=False` is for amounts the rules compute themselves (defeat XP), not the AI.
    A player's party members each receive the original amount, scaled by their own level.
    Above `max_level` XP still accumulates but no further level is gained."""
    if not raw and (amount < 0 or (capped and amount > rules.max_xp_per_event)):
        raise RuleViolation(
            "xp_out_of_range", f"XP award must be 0..{rules.max_xp_per_event:g}, got {amount}"
        )
    mods = modifiers or {}
    recipients = [actor]
    if not actor.is_npc:
        ids = set(actor.party_member_ids) - {actor.id}
        recipients += [m for m in party if m.id in ids]
    return [_apply(r, rules, amount, raw, mods.get(r.id, ())) for r in recipients]


def defeat_xp(enemy_level: int) -> int:
    """XP for defeating an enemy, before the one level scaling: legacy
    `Events.defeated_enemy` `max(25, level * 50)` without its extra division (BUG-03)."""
    return max(25, enemy_level * 50)
