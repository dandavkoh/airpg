"""Initiative, turn order and surprise after D&D 5e (docs/rules.md §14.1).

Initiative is a Dexterity check, `d20 + attribute modifier` (configurable attribute), rolled
once when a fight starts; the order holds for the whole fight. Ties go to the higher
attribute value, then to the player's side. Newcomers roll when they join.

The player's input is the player's turn. Between two inputs everyone after the player in this
round and everyone before the player in the next round takes their turn
(`turns_until_player`); a fight that starts begins with the first in the order.
A turn starts by regaining the reaction.

Surprise (D&D 2014): a combatant who notices no threat when the fight starts loses its first
turn; with the 2024 rule it rolls initiative with disadvantage instead. Hiders roll stealth
against each target's passive perception (`10 + perception values`); meeting it goes unnoticed.

Pure functions on the caller's copy (they roll with `state.rng`); the result is applied with
`SetInitiative`.
"""

import math
from collections.abc import Collection, Iterable
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.characters.actor import (
    ATTRIBUTE_BASELINE,
    Actor,
    attribute_modifier,
    effective_attribute,
)
from app.domain.combat import can_act, is_hostile
from app.domain.encounter import AttackSpec, Combat, Combatant, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.hiding import sense_side
from app.domain.ids import Id
from app.domain.items.load import load
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.checks import roll_d20, side_total
from app.domain.rules.combat import Edge, roll_edge
from app.domain.state import GameState

PASSIVE_DIE = 10  # D&D passive score: 10 instead of the d20
HANDS = "hands"  # gear slot type that holds weapons (defs/gear_slots.yaml)


def player_side(state: GameState) -> set[Id]:
    return {state.player_id, *state.actors[state.player_id].party_member_ids}


def fighters(state: GameState, scene: str, extra: Collection[Id] = ()) -> list[Id]:
    """Who takes part: the player, living party members here, hostile characters here who can
    act (hidden ones too: they lie in wait) and `extra` (targets, attackers) here."""
    side = player_side(state)
    found = [state.player_id]
    for a in state.actors.values():
        if a.id == state.player_id or a.location_id != scene or a.is_dead:
            continue
        if a.id in side or a.id in extra or (a.is_npc and is_hostile(state, a) and can_act(a)):
            found.append(a.id)
    return found


def initiative_edge(
    state: GameState, rules: CampaignRules, actor: Actor, surprised: bool
) -> Edge | None:
    """Only disadvantage exists here: surprise under the 2024 rule, or carrying too much."""
    initiative = rules.combat.initiative
    if surprised and initiative.surprise == "disadvantage":
        return Edge.DISADVANTAGE
    if initiative.overload_disadvantage and load(state, actor, rules.character).overloaded:
        return Edge.DISADVANTAGE
    return None


def roll_initiative(
    state: GameState,
    rules: CampaignRules,
    actor_id: Id,
    *,
    surprised: bool = False,
    die: int | None = None,
) -> Combatant:
    """`d20 + modifier` of the initiative attribute (10 without it); `die`: the player's d20."""
    actor = state.actors[actor_id]
    attribute = rules.combat.initiative.attribute
    score = (
        effective_attribute(actor, attribute, external_modifiers(state, actor))
        if attribute in actor.attributes
        else ATTRIBUTE_BASELINE
    )
    modifier = attribute_modifier(rules.character, score)
    edge = initiative_edge(state, rules, actor, surprised)
    kept, dice = roll_edge(state.rng, edge, die)
    return Combatant(
        actor_id=actor_id,
        initiative=kept + modifier,
        dice=dice,
        modifier=modifier,
        edge=edge,
        score=score,
        surprised=surprised and rules.combat.initiative.surprise == "lose_turn",
    )


def ordered(state: GameState, order: Iterable[Combatant]) -> list[Combatant]:
    """Highest initiative first; ties: higher attribute value, then the player's side (stable)."""
    side = player_side(state)
    return sorted(order, key=lambda c: (-c.initiative, -c.score, c.actor_id not in side))


def start(
    state: GameState,
    rules: CampaignRules,
    scene: str,
    *,
    extra: Collection[Id] = (),
    surprised: Collection[Id] = (),
    player_die: int | None = None,
) -> Combat:
    """Everyone taking part rolls initiative; the fight begins with the first in the order."""
    order = [
        roll_initiative(
            state,
            rules,
            i,
            surprised=i in surprised,
            die=player_die if i == state.player_id else None,
        )
        for i in fighters(state, scene, extra)
    ]
    return Combat(order=ordered(state, order))


def join(
    state: GameState, rules: CampaignRules, combat: Combat, scene: str, extra: Collection[Id] = ()
) -> Combat:
    """Newcomers roll and take their place; whoever left or no longer exists drops out (the
    fallen stay in the order, they are skipped)."""
    kept = [
        c
        for c in combat.order
        if c.actor_id in state.actors and state.actors[c.actor_id].location_id == scene
    ]
    known = {c.actor_id for c in kept}
    newcomers = [i for i in fighters(state, scene, extra) if i not in known]
    new = [roll_initiative(state, rules, i) for i in newcomers]
    if not new and len(kept) == len(combat.order):
        return combat
    if state.player_id not in known | {c.actor_id for c in new}:
        raise RuleViolation("not_present", "the player is not in this fight")
    return combat.model_copy(update={"order": ordered(state, [*kept, *new])})


class Turn(BaseModel):
    """One turn between two player inputs: it acts, it is down (dead, incapacitated), or it
    loses the turn to surprise. `repeat`: its second turn in the same stretch."""

    actor_id: Id
    round: int
    kind: Literal["act", "down", "surprised"]
    repeat: bool = False


def turns_until_player(
    state: GameState, combat: Combat, *, from_start: bool
) -> tuple[Combat, list[Turn]]:
    """The turns until it is the player's turn again: from the first in the order when the
    fight starts, else from the one after the player. A surprised player loses the turn and
    the order runs on. Reactions come back at the start of each turn."""
    ids = [c.actor_id for c in combat.order]
    if state.player_id not in ids:
        raise RuleViolation("not_present", "the player is not in this fight")
    current = {c.actor_id: c for c in combat.order}
    index = 0 if from_start else ids.index(state.player_id) + 1
    number, acted = combat.round, set[str]()
    turns: list[Turn] = []
    for _ in range(3 * len(ids) + 1):  # at most two rounds; the guard only stops a bug
        if index >= len(ids):
            index, number = 0, number + 1
        c = current[ids[index]]
        if c.actor_id == state.player_id and not c.surprised:
            order = [current[i] for i in ids]
            return combat.model_copy(update={"round": number, "order": order}), turns
        c = c.model_copy(update={"reaction_used": False, "surprised": False})
        if current[c.actor_id].surprised:
            turns.append(Turn(actor_id=c.actor_id, round=number, kind="surprised"))
        elif c.actor_id != state.player_id:
            able = can_act(state.actors[c.actor_id])
            kind: Literal["act", "down"] = "act" if able else "down"
            repeat = c.actor_id in acted
            turns.append(Turn(actor_id=c.actor_id, round=number, kind=kind, repeat=repeat))
            acted |= {c.actor_id} if able else set()
        current[c.actor_id] = c
        index += 1
    raise RuleViolation("invalid_action", "the turn order never reaches the player")


def begin_player_turn(state: GameState, combat: Combat) -> Combat:
    """The player regains the reaction; a readied action not set off expires."""
    order = [
        c.model_copy(update={"reaction_used": False}) if c.actor_id == state.player_id else c
        for c in combat.order
    ]
    return combat.model_copy(update={"order": order, "readied": None})


def can_react(combat: Combat, actor_id: Id) -> bool:
    c = combat.get(actor_id)
    return c is not None and not c.surprised and not c.reaction_used


def use_reaction(combat: Combat, actor_id: Id) -> Combat:
    order = [
        c.model_copy(update={"reaction_used": True}) if c.actor_id == actor_id else c
        for c in combat.order
    ]
    return combat.model_copy(update={"order": order})


def combat_minutes(combat: Combat, rules: CampaignRules) -> int:
    """The fight's game time: its rounds at `round_seconds` each, rounded up to minutes."""
    return math.ceil(combat.round * rules.combat.initiative.round_seconds / 60)


# --- surprise --------------------------------------------------------------------------


class StealthRoll(BaseModel):
    actor_id: Id
    die: int
    total: int


class Notice(BaseModel):
    actor_id: Id
    passive_perception: int
    surprised: bool = Field(description="Every hider's stealth met its passive perception.")


class Ambush(BaseModel):
    """Who sprang the ambush, their stealth rolls and who noticed it."""

    by_player: bool
    stealth: list[StealthRoll]
    notices: list[Notice]

    @property
    def surprised(self) -> set[Id]:
        return {n.actor_id for n in self.notices if n.surprised}


def passive_perception(state: GameState, rules: CampaignRules, actor: Actor) -> int:
    return side_total(sense_side(state, actor, rules, hiding=False), PASSIVE_DIE)


def ambush(
    state: GameState,
    rules: CampaignRules,
    hiders: Collection[Id],
    targets: Collection[Id],
    *,
    by_player: bool,
    die: int | None = None,
) -> Ambush:
    """Each hider rolls stealth once (`die` for the player's); a target is surprised when every
    roll meets its passive perception."""
    rolls = []
    for hider in hiders:
        side = sense_side(state, state.actors[hider], rules, hiding=True)
        rolled = roll_d20(state.rng, die if hider == state.player_id else None)
        rolls.append(StealthRoll(actor_id=hider, die=rolled, total=side_total(side, rolled)))
    notices = []
    for target in targets:
        passive = passive_perception(state, rules, state.actors[target])
        noticed = any(r.total < passive for r in rolls)
        notices.append(Notice(actor_id=target, passive_perception=passive, surprised=not noticed))
    return Ambush(by_player=by_player, stealth=rolls, notices=notices)


def lurkers(state: GameState, scene: str) -> list[Id]:
    """Hostile characters hidden here who can act: they spring an ambush."""
    return [
        a.id
        for a in state.actors.values()
        if a.is_npc
        and a.hidden_from_player
        and a.location_id == scene
        and can_act(a)
        and is_hostile(state, a)
    ]


def attack_edge(state: GameState, spec: AttackSpec, unaware: Collection[Id] = ()) -> Edge | None:
    """Advantage for an unseen attacker: hidden from the player, or striking targets that did
    not notice it (an ambush's first blows)."""
    attacker = state.actors[spec.attacker_id]
    if attacker.hidden_from_player or all(t.target_id in unaware for t in spec.targets):
        return Edge.ADVANTAGE
    return None


# --- rule-made attacks (no AI): a fallback action, a new target, an opportunity attack ---


def wielded_weapon(state: GameState, actor: Actor) -> Id | None:
    """An equipped item in a hand slot, a weapon first; None is barehanded."""
    held = [
        state.things[i]
        for i in dict.fromkeys(actor.gear.values())
        if state.things[i].gear_slot == HANDS
    ]
    weapons = [t for t in held if "weapon" in (t.item_type or "").lower()]
    return (weapons or held)[0].id if held else None


def _can_be_hit(state: GameState, actor_id: Id, scene: str) -> bool:
    actor = state.actors.get(actor_id)
    return actor is not None and actor.location_id == scene and not actor.is_dead


def fallback_target(state: GameState, combat: Combat, attacker_id: Id) -> Id | None:
    """The other side's first in the order who can be hit; the player first for its enemies."""
    attacker = state.actors[attacker_id]
    scene = attacker.location_id or ""
    side = player_side(state)
    if attacker_id in side:
        foes = [
            c.actor_id
            for c in combat.order
            if c.actor_id not in side
            and is_hostile(state, state.actors[c.actor_id])
            and not state.actors[c.actor_id].hidden_from_player
        ]
    else:
        foes = [state.player_id, *(c.actor_id for c in combat.order if c.actor_id in side)]
    return next((f for f in foes if _can_be_hit(state, f, scene)), None)


def default_attack(state: GameState, combat: Combat, attacker_id: Id) -> AttackSpec | None:
    """The attack of an enemy the plan left out: its wielded weapon at the first target.
    ponytail: no attack skill or damage attribute (base values only); pick them from the
    actor's best combat skill when rule attacks feel too weak (BL-67)."""
    target = fallback_target(state, combat, attacker_id)
    if target is None:
        return None
    attacker = state.actors[attacker_id]
    return AttackSpec(
        attacker_id=attacker_id,
        targets=[TargetSpec(target_id=target)],
        weapon_id=wielded_weapon(state, attacker),
    )


def retarget(state: GameState, combat: Combat, spec: AttackSpec) -> AttackSpec | None:
    """Targets who fell or left before the attacker's turn are dropped; with none left the
    attack goes to a fallback target (D&D: the attacker picks a new one on its turn)."""
    scene = state.actors[spec.attacker_id].location_id or ""
    targets = [t for t in spec.targets if _can_be_hit(state, t.target_id, scene)]
    if targets:
        same = len(targets) == len(spec.targets)
        return spec if same else spec.model_copy(update={"targets": targets})
    target = fallback_target(state, combat, spec.attacker_id)
    if target is None:
        return None
    return spec.model_copy(update={"targets": [TargetSpec(target_id=target)], "area": False})
