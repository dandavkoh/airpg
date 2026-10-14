"""Attacks between actors in the game state (FP-095, FP-096, FP-097). Source: `api.js`
`computeAttackOutcome`, `resolveWeaponData`, `resolveAreaAttackToolCall`,
`getCombatActionUnavailableReason`.

The AI only names who attacks whom with what (`AttackSpec`); the rules here roll with the
campaign RNG and turn the outcome into `ChangeHealth` commands. An area attack makes one
shared roll; each target's position changes its defense and damage like legacy.
"""

import math
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import (
    Actor,
    attribute_modifier,
    effective_attribute,
    effective_skill,
)
from app.domain.characters.dispositions import hostile_toward
from app.domain.characters.skills import SkillRegistry
from app.domain.commands import (
    AddStatusEffect,
    ChangeHealth,
    Command,
    RemoveStatusEffect,
    SetHidden,
)
from app.domain.errors import RuleViolation
from app.domain.ids import Id, slugify
from app.domain.modifiers import external_modifiers
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.checks import bounded_circumstance, roll_d20
from app.domain.rules.combat import (
    AttackResult,
    DefenseOption,
    rarity_damage_multiplier,
    resolve_attack,
    weapon_base_damage,
)
from app.domain.state import GameState

DEFAULT_DAMAGE_ATTRIBUTE = "strength"
DEFAULT_DEFENSE_SKILLS = ("Dodge",)  # legacy fell back to Evade/Deflect; the skill list has Dodge


class AreaPosition(StrEnum):
    CENTER = "center"
    NEAR = "near"
    EDGE = "edge"
    BEHIND_COVER = "behind_cover"
    UNCERTAIN = "uncertain"


# legacy `positionAdjustments`: defense bonus for the target, damage multiplier
POSITIONS = {
    AreaPosition.CENTER: (0, 1.0),
    AreaPosition.NEAR: (2, 1.0),
    AreaPosition.EDGE: (4, 0.5),
    AreaPosition.BEHIND_COVER: (6, 0.5),
    AreaPosition.UNCERTAIN: (2, 1.0),
}


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TargetSpec(_Spec):
    target_id: Id
    effectiveness: int | None = Field(None, ge=1, le=5)
    position: AreaPosition = AreaPosition.CENTER  # area attacks only
    defense_skills: list[str] = []
    toughness_attribute: Id | None = None
    circumstances: list[int] = []


class AttackSpec(_Spec):
    attacker_id: Id
    targets: list[TargetSpec] = Field(min_length=1)
    weapon_id: Id | None = None  # None: barehanded or natural weapons
    attack_skill: str | None = None
    damage_attribute: Id | None = None
    circumstances: list[int] = []
    area: bool = False


class AttackOutcome(BaseModel):
    attacker_id: Id
    target_id: Id
    weapon_id: Id | None
    area: bool = False
    position: AreaPosition | None = None
    circumstances_dropped: bool = False  # out of bounds (BUG-05), rolled without them
    result: AttackResult


def can_act(actor: Actor) -> bool:
    """Legacy `getCombatActionUnavailableReason`: the dead and those at 0 health cannot."""
    return not actor.is_dead and not actor.is_incapacitated and actor.health > 0


def _skill(state: GameState, actor: Actor, name: str | None) -> tuple[int, str | None]:
    """Skill value (0 when unknown or missing, like legacy) and the skill's attribute."""
    found = SkillRegistry(skills=state.skills).find(name) if name else None
    if found is None:
        return 0, None
    value = effective_skill(actor, found.id, external_modifiers(state, actor))
    return value or 0, found.attribute


def _attribute(actor: Actor, name: str | None) -> str | None:
    if not name:
        return None
    return next((a for a in actor.attributes if normalize(a) == normalize(name)), None)


def _modifier(state: GameState, rules: CampaignRules, actor: Actor, attribute: str | None) -> int:
    if attribute is None:
        return 0
    value = effective_attribute(actor, attribute, external_modifiers(state, actor))
    return attribute_modifier(rules.character, value)


def _weapon_damage(
    state: GameState, rules: CampaignRules, attacker: Actor, weapon_id: str | None
) -> float:
    if weapon_id is None:
        return weapon_base_damage(rules.combat, attacker.level, rules.combat.barehanded_rating)
    if weapon_id not in attacker.inventory:
        raise RuleViolation("not_held", f"{attacker.id!r} does not carry {weapon_id!r}")
    weapon = state.things[weapon_id]
    rating = rarity_damage_multiplier(slugify(weapon.rarity)) if weapon.rarity else 1.0
    return weapon_base_damage(rules.combat, weapon.level or attacker.level, rating)


def resolve(
    state: GameState, spec: AttackSpec, rules: CampaignRules, scene: str
) -> tuple[list[AttackOutcome], list[Command]]:
    """Rolls the attack with `state.rng` (the caller's copy) and returns the outcomes and the
    damage commands. Everyone involved must be at `scene` and able to act or be hit."""
    attacker = state.actors.get(spec.attacker_id)
    if attacker is None or attacker.location_id != scene:
        raise RuleViolation("not_present", f"attacker {spec.attacker_id!r} is not here")
    if not can_act(attacker):
        raise RuleViolation("cannot_act", f"{attacker.id!r} cannot attack")
    ids = [t.target_id for t in spec.targets]
    if len(set(ids)) != len(ids):
        raise RuleViolation("duplicate_target", "each target only once")
    if len(ids) > 1 and not spec.area:
        raise RuleViolation("invalid_action", "several targets need an area attack")
    if attacker.id in ids:
        raise RuleViolation("invalid_action", "an attacker does not attack itself")
    skill_value, skill_attribute = _skill(state, attacker, spec.attack_skill)
    damage_attribute = _attribute(attacker, spec.damage_attribute) or DEFAULT_DAMAGE_ATTRIBUTE
    attack_attribute = _attribute(attacker, skill_attribute) or damage_attribute
    weapon = _weapon_damage(state, rules, attacker, spec.weapon_id)
    die = roll_d20(state.rng)  # one roll, shared by all targets of an area attack
    outcomes: list[AttackOutcome] = []
    commands: list[Command] = []
    if attacker.hidden_from_player:  # HIDE-5: attacking reveals, hit or miss
        commands.append(SetHidden(actor_id=attacker.id, hidden=False))
    for target_spec in spec.targets:
        target = state.actors.get(target_spec.target_id)
        if target is None or target.location_id != scene or target.is_dead:
            raise RuleViolation("not_present", f"target {target_spec.target_id!r} is not here")
        defense_skills = target_spec.defense_skills or list(DEFAULT_DEFENSE_SKILLS)
        defenses = [
            DefenseOption(value=_skill(state, target, s)[0], level_bonus=True)
            for s in defense_skills
        ]
        bonus, multiplier = POSITIONS[target_spec.position] if spec.area else (0, 1.0)
        circumstances = [*spec.circumstances, *target_spec.circumstances]
        try:
            bounded_circumstance(
                circumstances,
                rules.combat.max_circumstance_entry,
                rules.combat.max_circumstance_total,
            )
            dropped = False
        except RuleViolation:  # like checks: the roll happens without them
            circumstances, dropped = [], True
        result = resolve_attack(
            rules.combat,
            state.rng,
            attacker_level=attacker.level,
            attack_skill=skill_value,
            attack_attribute_modifier=_modifier(state, rules, attacker, attack_attribute),
            position_modifier=-bonus,
            damage_attribute_modifier=_modifier(state, rules, attacker, damage_attribute),
            weapon_damage=weapon,
            defender_level=target.level,
            defenses=defenses,
            toughness_modifier=_modifier(
                state, rules, target, _attribute(target, target_spec.toughness_attribute)
            ),
            circumstances=circumstances,
            effectiveness=target_spec.effectiveness,
            defender_health=target.health,
            die=die,
        )
        if multiplier != 1 and result.damage > 0:
            damage = float(math.ceil(result.damage * multiplier))
            remaining = max(0.0, target.health - damage)
            result = result.model_copy(
                update={"damage": damage, "remaining_health": remaining, "defeated": remaining <= 0}
            )
        outcomes.append(
            AttackOutcome(
                attacker_id=attacker.id,
                target_id=target.id,
                weapon_id=spec.weapon_id,
                area=spec.area,
                position=target_spec.position if spec.area else None,
                circumstances_dropped=dropped,
                result=result,
            )
        )
        if result.damage > 0:
            commands.append(ChangeHealth(actor_id=target.id, delta=-result.damage))
            if result.remaining_health:  # effects only on a living target
                commands += _on_hit(state, target.id, spec.weapon_id)
    return outcomes, commands


def _on_hit(state: GameState, target_id: str, weapon_id: str | None) -> list[Command]:
    """Target effects of the weapon and its installed modules (legacy target-status-effect
    contributors); hitting again refreshes an effect."""
    if weapon_id is None:
        return []
    weapon = state.things[weapon_id]
    sources = [weapon, *(state.things[m] for m in weapon.installed_module_ids)]
    current = {e.id for e in state.actors[target_id].status_effects}
    commands: list[Command] = []
    for effect in (e for thing in sources for e in thing.effects_on_target):
        if effect.id in current:
            commands.append(RemoveStatusEffect(actor_id=target_id, effect_id=effect.id))
        commands.append(AddStatusEffect(actor_id=target_id, effect=effect))
        current.add(effect.id)
    return commands


def hostile_here(state: GameState, scene: str) -> bool:
    """Is anyone hostile to the player still able to fight at `scene`?"""
    return any(
        a.is_npc and is_hostile(state, a) and a.location_id == scene and can_act(a)
        for a in state.actors.values()
    )


def is_hostile(state: GameState, npc: Actor) -> bool:
    """Legacy `isNpcHostileToCurrentPlayer`: the flag of a generated enemy, or dispositions at
    a hostile threshold (REL-6)."""
    return npc.is_hostile or hostile_toward(npc, state.player_id)
