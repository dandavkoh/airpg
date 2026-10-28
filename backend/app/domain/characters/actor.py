"""Actor core: attributes, skills, point pools and health (FP-030, FP-031, FP-033, FP-036).

Source: `Player.js` (`getModifiedAttribute`, `#calculateAttributeModifier`,
`#evaluatePointPoolState`, `#calculateBaseHealth`, `setAttribute`, `increaseSkill`,
`applyStatusEffectNeedBarsToAll`). BUG-02 and BUG-07 fixed, see docs/rules.md §6-7.
"""

import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.attributes import Modifier, default_attributes
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spells import Spell
from app.domain.characters.status_effects import StatusEffect
from app.domain.errors import RuleViolation
from app.domain.fields import Count, Label, Level, Name, Text
from app.domain.ids import Id
from app.domain.rules.checks import CheckSide
from app.domain.rules.formulas import evaluate, normalize_variable_key
from app.domain.world.clock import Segment
from app.domain.world.time import GameTime

ATTRIBUTE_BASELINE = 10
SKILL_BASELINE = 1
CORPSE_COUNTDOWN_TURNS = 5


class CharacterRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", coerce_numbers_to_str=True)

    attribute_modifier: str = "floor((value - 10) / 2)"
    attribute_pool: str = "ceil(level * (number_of_attributes / 2))"
    skill_pool: str = "level * ceil(number_of_skills / 5)"
    max_attribute: str = "infinity"
    max_skill: str = "infinity"
    min_attribute: int = 1
    min_skill: int = 0
    max_level: int = Field(20, ge=1)
    base_health_per_level: float = 15
    health_regen_percent_per_minute: float = Field(0.01736111111, ge=0)
    xp_threshold: float = Field(100, gt=0)
    xp_rollover_multiplier: float = Field(2 / 3, ge=0, le=1)
    max_xp_per_event: float = Field(100, ge=0)
    carry_attribute: str = "strength"  # capacity = attribute x carry_kg_per_point
    carry_kg_per_point: float = Field(5, ge=0)
    overloaded_travel_factor: float = Field(1.5, ge=1)


class Ability(BaseModel):
    """Narrative ability (FP-034); mechanics are spells (FP-182) or NF-04. It has no level of its
    own: it works at the strength of its owner's current level, so it grows with them."""

    name: Name
    description: Text = ""
    short_description: Text = ""
    type: Label = ""  # Passive, Active, ... (AI vocabulary)


MAX_GOALS = 4  # kept per character, all of them in the prompt


class Personality(BaseModel):
    type: Text = ""
    traits: Text = ""
    notes: Text = ""
    goals: list[Text] = Field([], max_length=MAX_GOALS)
    short_term_arc: Text = ""
    long_term_arc: Text = ""
    ai_notes: Text = ""


class Routine(BaseModel):
    """NF-14: where an NPC wants to be in each part of the day (segment -> location id);
    a season index may override it. Missing segments: stay where they are."""

    schedule: dict[Segment, Id] = {}
    seasons: dict[int, dict[Segment, Id]] = {}

    def target(self, segment: Segment, season: int) -> str | None:
        return self.seasons.get(season, {}).get(segment) or self.schedule.get(segment)


class Leg(BaseModel):
    """One exit of a journey and when the NPC reaches its end."""

    exit_id: Id
    to_location_id: Id
    arrives: GameTime


class Journey(BaseModel):
    destination_id: Id
    legs: list[Leg]
    errand: bool = False  # an own goal (NF-14 offscreen): the routine waits until it is done


class Sighting(BaseModel):
    """Where and when the player last saw this actor."""

    location_id: Id
    time: GameTime


class Actor(BaseModel):
    """Legacy `Player` (player and NPC are one class), persisted fields of §15 A.1.

    Derived legacy fields (max health, free points, need-bar applicability, embedded item
    copies in gear) are not stored; see docs/data-model.md."""

    id: Id
    name: Name
    aliases: list[Name] = []
    description: Text = ""
    short_description: Text = ""
    class_name: Label = ""
    race: Label = ""
    gender: Label = ""
    image_id: Id | None = None
    is_npc: bool = False
    is_hostile: bool = False
    hidden_from_player: bool = False
    faction_id: Id | None = None
    level: Level = 1
    experience: float = Field(0, ge=0)
    health: float = Field(ge=0)
    health_attribute: Id = "constitution"
    attributes: dict[Id, int]
    skills: dict[Id, int] = {}
    abilities: list[Ability] = []
    declined_abilities: list[Name] = []
    pending_abilities: dict[int, list[Ability]] = {}  # level-up -> choices offered for it
    spells: list[Spell] = []  # FP-182
    # learned at the spell limit with `forget_to_learn`: each waits for a spell to forget
    pending_spells: list[Spell] = []
    ability_swap_level: int = Field(0, ge=0)  # the last level-up whose choice was made
    party_member_ids: list[Id] = []
    was_ever_in_party: bool = False
    status_effects: list[StatusEffect] = []
    need_bars: dict[Id, float] = {}
    inventory: dict[Id, Count] = {}  # item id -> stack count
    gear: dict[Id, Id] = {}  # slot id -> equipped item id (the item stays in inventory)
    implants: dict[Id, list[Id]] = {}  # FP-181: implant slot -> item ids (in inventory)
    currency: int = Field(0, ge=0)
    willing_to_trade: bool = True
    trade_inventory: dict[Id, Count] = {}  # FP-084: stock offered for barter
    trade_refused_until: GameTime | None = None  # FP-084: no trading before this time
    barter_stock_updated: GameTime | None = None  # FP-084: last daily stock refresh
    location_id: Id | None = None
    previous_location_id: Id | None = None
    last_seen: Sighting | None = None
    dispositions: dict[Id, dict[Id, int]] = {}  # other actor -> disposition type -> value
    faction_standings: dict[Id, int] = {}
    important_memories: list[Text] = []
    personality: Personality = Personality()
    resistances: Text = ""
    vulnerabilities: Text = ""
    is_dead: bool = False
    is_incapacitated: bool = False
    persist_when_dead: bool = False
    corpse_countdown: int | None = Field(default=None, ge=0)
    routine: Routine | None = None  # NF-14: daily schedule
    important: bool = False  # NF-14: acts offscreen with its own goals (legacy important NPCs)
    sketch: bool = False  # B8-09: from `npc_appear`, a background job fills in the rest
    last_offscreen: GameTime | None = None  # NF-14: when it last acted offscreen
    journey: Journey | None = None  # NF-14: on the way (still at `location_id` until a leg ends)


def new_actor(
    rules: CharacterRules,
    registry: SkillRegistry,
    *,
    id: str,
    name: str,
    is_npc: bool = False,
    level: int = 1,
) -> Actor:
    """Fresh actor: default attributes, every registered skill at 1, full health."""
    actor = Actor(
        id=id,
        name=name,
        is_npc=is_npc,
        level=_checked_level(rules, level),
        health=0,
        attributes={key: d.default for key, d in default_attributes().items()},
        skills=dict.fromkeys(registry.skills, SKILL_BASELINE),
    )
    actor.health = max_health(actor, rules)
    return actor


def _checked_level(rules: CharacterRules, level: int) -> int:
    if not 1 <= level <= rules.max_level:
        raise RuleViolation("level_out_of_range", f"level must be 1..{rules.max_level}")
    return level


def _sum(actor: Actor, modifiers: Sequence[Modifier], kind: str, target: str) -> int:
    own = [m for effect in actor.status_effects for m in effect.modifiers()]
    return sum(m.amount for m in [*own, *modifiers] if m.kind == kind and m.target == target)


def effective_attribute(actor: Actor, attribute: str, modifiers: Sequence[Modifier] = ()) -> int:
    """Base + the actor's own status effects + external modifiers (equipment, location,
    equipper effects; passed in until items and locations exist in B2)."""
    if attribute not in actor.attributes:
        raise RuleViolation("unknown_attribute", f"{actor.id} has no attribute {attribute!r}")
    return actor.attributes[attribute] + _sum(actor, modifiers, "attribute", attribute)


def effective_skill(actor: Actor, skill: str, modifiers: Sequence[Modifier] = ()) -> int | None:
    """`None` when the actor lacks the skill (a check then doubles the attribute bonus)."""
    if skill not in actor.skills:
        return None
    return actor.skills[skill] + _sum(actor, modifiers, "skill", skill)


def attribute_modifier(rules: CharacterRules, value: int) -> int:
    """The single attribute bonus formula (BUG-02), used by checks, combat and pools."""
    return math.floor(evaluate(rules.attribute_modifier, {"value": value}))


def check_side(
    actor: Actor,
    rules: CharacterRules,
    *,
    skill: str | None,
    attribute: str | None,
    modifiers: Sequence[Modifier] = (),
) -> CheckSide:
    """Values for `resolve_check`. An unknown skill counts as missing and is NOT registered
    anywhere (BUG-06)."""
    bonus = (
        attribute_modifier(rules, effective_attribute(actor, attribute, modifiers))
        if attribute
        else 0
    )
    value = effective_skill(actor, skill, modifiers) if skill else None
    return CheckSide(skill=value, attribute_bonus=bonus)


# --- health (FP-036) ---------------------------------------------------------------


def max_health(actor: Actor, rules: CharacterRules, modifiers: Sequence[Modifier] = ()) -> int:
    """`max(1, floor(base_health_per_level + (health attribute / 2) * (level + 1)))`."""
    attribute = actor.health_attribute
    value = (
        effective_attribute(actor, attribute, modifiers)
        if attribute in actor.attributes
        else ATTRIBUTE_BASELINE
    )
    return max(1, math.floor(rules.base_health_per_level + value / 2 * (actor.level + 1)))


def change_health(
    actor: Actor, rules: CharacterRules, delta: float, modifiers: Sequence[Modifier] = ()
) -> float:
    """Apply damage or healing, clamped to 0..max. Returns the applied change."""
    before = actor.health
    actor.health = min(max(0.0, before + delta), max_health(actor, rules, modifiers))
    return actor.health - before


def reconcile_health(actor: Actor, previous_max: float, new_max: float) -> None:
    """After a max-health change: a gain adds the same amount (capped), a loss only clamps.
    Removing a buff therefore never takes back health that was gained."""
    if new_max > previous_max:
        actor.health = min(new_max, actor.health + new_max - previous_max)
    else:
        actor.health = min(actor.health, new_max)


def regenerate_health(
    actor: Actor, rules: CharacterRules, minutes: int, modifiers: Sequence[Modifier] = ()
) -> float:
    """Passive regeneration: `max * percent / 100` per elapsed game minute, capped at max.
    Returns the healed amount. Time never runs backwards."""
    check_minutes(minutes)
    maximum = max_health(actor, rules, modifiers)
    if actor.is_dead or actor.health >= maximum:
        return 0.0
    before = actor.health
    per_minute = maximum * rules.health_regen_percent_per_minute / 100
    actor.health = min(maximum, before + per_minute * minutes)
    return actor.health - before


def check_minutes(minutes: int) -> None:
    if minutes < 0:
        raise RuleViolation("time_backwards", f"elapsed minutes must be >= 0, got {minutes}")


def preserve_health_ratio(actor: Actor, previous_max: float, new_max: float) -> None:
    """Gear changes keep the health ratio (legacy `#preserveHealthRatioAfterGearChange`)."""
    actor.health = min(new_max, actor.health / previous_max * new_max)


def set_level(
    actor: Actor, rules: CharacterRules, level: int, modifiers: Sequence[Modifier] = ()
) -> None:
    """GM level change: health keeps its ratio to max health (legacy `setLevel`)."""
    old_max = max_health(actor, rules, modifiers)
    actor.level = _checked_level(rules, level)
    actor.health = actor.health / old_max * max_health(actor, rules, modifiers)


# --- point pools and writes (FP-033, BUG-07) -----------------------------------------


class PointPools(BaseModel):
    attribute_total: float
    attribute_remaining: int
    skill_total: float
    skill_remaining: int
    max_attribute: float
    max_skill: float


def point_pools(actor: Actor, rules: CharacterRules, registry: SkillRegistry) -> PointPools:
    """Free points are derived, never stored. Attributes spend from baseline 10, skills from 1."""
    attributes = {
        normalize_variable_key(key): {"value": v, "bonus": attribute_modifier(rules, v)}
        for key, v in actor.attributes.items()
    }
    skill_ids = set(registry.skills) | set(actor.skills)
    skills = {
        normalize_variable_key(key): actor.skills.get(key, SKILL_BASELINE) for key in skill_ids
    }
    variables = {
        "level": actor.level,
        "number_of_attributes": len(attributes),
        "number_of_skills": len(skills),
        "attribute": attributes,
        "attribute_modified": attributes,
        "skill": skills,
    }
    attribute_total = evaluate(rules.attribute_pool, variables)
    skill_total = evaluate(rules.skill_pool, variables)
    attribute_spent = sum(v - ATTRIBUTE_BASELINE for v in actor.attributes.values())
    skill_spent = sum(max(0, v - SKILL_BASELINE) for v in skills.values())
    return PointPools(
        attribute_total=attribute_total,
        attribute_remaining=math.floor(attribute_total - attribute_spent),
        skill_total=skill_total,
        skill_remaining=math.floor(skill_total - skill_spent),
        max_attribute=evaluate(rules.max_attribute, variables),
        max_skill=evaluate(rules.max_skill, variables),
    )


def attribute_growth(
    actor: Actor, rules: CharacterRules, registry: SkillRegistry, from_level: int
) -> int:
    """How much the attribute pool grew since `from_level` (NPC level-up budget)."""
    old = actor.model_copy(update={"level": from_level})
    grown = point_pools(actor, rules, registry).attribute_total
    return max(0, math.floor(grown - point_pools(old, rules, registry).attribute_total))


def set_attribute(
    actor: Actor,
    rules: CharacterRules,
    registry: SkillRegistry,
    attribute: str,
    value: int,
    modifiers: Sequence[Modifier] = (),
) -> None:
    """Every write path checks bounds and, for increases, the free attribute points."""
    if attribute not in actor.attributes:
        raise RuleViolation("unknown_attribute", f"{actor.id} has no attribute {attribute!r}")
    pools = point_pools(actor, rules, registry)
    if not rules.min_attribute <= value <= pools.max_attribute:
        raise RuleViolation(
            "attribute_out_of_range",
            f"{attribute} must be {rules.min_attribute}..{pools.max_attribute:g}, got {value}",
        )
    increase = value - actor.attributes[attribute]
    if increase > pools.attribute_remaining:
        raise RuleViolation("not_enough_points", f"{increase} attribute points needed")
    old_max = max_health(actor, rules, modifiers)
    actor.attributes[attribute] = value
    reconcile_health(actor, old_max, max_health(actor, rules, modifiers))


def set_skill(
    actor: Actor, rules: CharacterRules, registry: SkillRegistry, skill: str, value: int
) -> None:
    """Only registered skills (BUG-06); bounds and free skill points are checked."""
    if skill not in registry.skills:
        raise RuleViolation("unknown_skill", f"skill {skill!r} is not registered")
    pools = point_pools(actor, rules, registry)
    if not rules.min_skill <= value <= pools.max_skill:
        raise RuleViolation(
            "skill_out_of_range",
            f"{skill} must be {rules.min_skill}..{pools.max_skill:g}, got {value}",
        )
    current = actor.skills.get(skill, SKILL_BASELINE)
    cost = max(0, value - SKILL_BASELINE) - max(0, current - SKILL_BASELINE)
    if cost > pools.skill_remaining:
        raise RuleViolation("not_enough_points", f"{cost} skill points needed")
    actor.skills[skill] = value


def increase_skill(
    actor: Actor, rules: CharacterRules, registry: SkillRegistry, skill: str, amount: int = 1
) -> int:
    if amount <= 0:
        raise RuleViolation("invalid_amount", "amount must be a positive integer")
    set_skill(actor, rules, registry, skill, actor.skills.get(skill, SKILL_BASELINE) + amount)
    return actor.skills[skill]


# --- status effects (FP-038) ---------------------------------------------------------


def add_status_effect(
    actor: Actor, rules: CharacterRules, effect: StatusEffect, modifiers: Sequence[Modifier] = ()
) -> None:
    """Add or replace (same id); a resulting max-health change is reconciled."""
    old_max = max_health(actor, rules, modifiers)
    actor.status_effects = [e for e in actor.status_effects if e.id != effect.id] + [effect]
    reconcile_health(actor, old_max, max_health(actor, rules, modifiers))


def remove_status_effect(
    actor: Actor, rules: CharacterRules, effect_id: str, modifiers: Sequence[Modifier] = ()
) -> bool:
    old_max = max_health(actor, rules, modifiers)
    kept = [e for e in actor.status_effects if e.id != effect_id]
    if len(kept) == len(actor.status_effects):
        return False
    actor.status_effects = kept
    reconcile_health(actor, old_max, max_health(actor, rules, modifiers))
    return True


# --- death and incapacitation (FP-037) -----------------------------------------------


def kill(actor: Actor, *, in_player_party: bool = False) -> dict[Id, int]:
    """Health 0, gear unequipped, inventory dropped (returned for the location). Party
    members persist; others get a corpse countdown in turns."""
    actor.is_dead = True
    actor.is_incapacitated = False
    actor.health = 0
    actor.persist_when_dead = actor.persist_when_dead or in_player_party
    actor.corpse_countdown = None if actor.persist_when_dead else CORPSE_COUNTDOWN_TURNS
    dropped, actor.inventory, actor.gear = actor.inventory, {}, {}
    return dropped


def incapacitate(actor: Actor) -> None:
    """Out of action without any health change."""
    if actor.is_dead:
        raise RuleViolation("actor_dead", f"{actor.id} is dead")
    actor.is_incapacitated = True


def revive(actor: Actor) -> None:
    """Clears death and incapacitation (the legacy `/heal` left "Deceased" behind, BUG-11)."""
    if actor.is_dead and actor.health <= 0:
        actor.health = 1
    actor.is_dead = actor.is_incapacitated = False
    actor.corpse_countdown = None


def finalize_turn(actor: Actor) -> bool:
    """Counts the corpse down once per turn; True when the corpse should be removed."""
    if actor.is_dead and actor.corpse_countdown:
        actor.corpse_countdown -= 1
    return actor.is_dead and actor.corpse_countdown == 0
