"""The fight inside a turn (docs/rules.md §14.1): how it starts (initiative, surprise), the
opportunity attacks of a flight and how it ends. The turn pipeline (`turn_service.py`) calls
these; they roll with the campaign RNG on copies and return the new state."""

from collections.abc import Collection

from pydantic import BaseModel, Field

from app.ai.proposals import apply_all
from app.domain.combat import AttackOutcome, can_act, hostile_here, is_hostile, resolve
from app.domain.commands import AdvanceTime, Command, SetCombat, SetInitiative
from app.domain.encounter import AttackSpec, Combat, Combatant, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.ids import Id
from app.domain.initiative import (
    Ambush,
    ambush,
    attack_edge,
    can_react,
    combat_minutes,
    fighters,
    join,
    lurkers,
    player_side,
    start,
    use_reaction,
    wielded_weapon,
)
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState


class InitiativeRecord(BaseModel):
    """A fight that started in this turn: the rolled order and, for an ambush, who noticed."""

    order: list[Combatant]
    ambush: Ambush | None = Field(None, description="Stealth against passive perception.")


def begin(
    state: GameState,
    rules: CampaignRules,
    scene: str,
    *,
    extra: Collection[Id] = (),
    hiders: Collection[Id] = (),
    by_player: bool = False,
    player_die: int | None = None,
) -> tuple[GameState, InitiativeRecord]:
    """Everyone rolls initiative. `hiders` spring an ambush: their stealth against the passive
    perception of the other side (the player's side when characters lie in wait)."""
    candidate = state.model_copy(deep=True)
    sprung: Ambush | None = None
    if hiders:
        side = player_side(candidate)
        targets = [i for i in fighters(candidate, scene, extra) if (i in side) != by_player]
        sprung = ambush(candidate, rules, hiders, targets, by_player=by_player)
    combat = start(
        candidate,
        rules,
        scene,
        extra=extra,
        surprised=sprung.surprised if sprung else (),
        player_die=player_die,
    )
    candidate = apply_all(candidate, [SetInitiative(combat=combat)], rules)
    # lurkers who stay hidden are not revealed by the record; those springing it are
    seen = [
        c
        for c in combat.order
        if c.actor_id in hiders or not candidate.actors[c.actor_id].hidden_from_player
    ]
    return candidate, InitiativeRecord(order=seen, ambush=sprung)


def rejoin(
    state: GameState, rules: CampaignRules, scene: str, extra: Collection[Id] = ()
) -> GameState:
    """Newcomers to a running fight roll and take their place; who left drops out."""
    if state.combat is None:
        return state
    candidate = state.model_copy(deep=True)
    assert candidate.combat is not None
    combat = join(candidate, rules, candidate.combat, scene, extra)
    return apply_all(candidate, [SetInitiative(combat=combat)], rules)


def sprung_or_started(state: GameState, scene: str) -> tuple[list[Id], bool]:
    """Hidden enemies lying in wait spring an ambush; a fight the story started needs its
    order. Returns the hiders and whether a fight begins now."""
    if state.combat is not None:
        return [], False
    hiders = lurkers(state, scene)
    return hiders, bool(hiders) or state.in_combat


def opportunity_attacks(
    state: GameState, rules: CampaignRules, scene: str, notes: list[str]
) -> tuple[GameState, list[AttackOutcome]]:
    """Leaving a fight without disengaging: every enemy who can act and still has its
    reaction strikes the player once, in initiative order.
    ponytail: no positions or reach, every enemy in the fight counts; add reach with a map
    (BL-65)."""
    combat = state.combat
    if combat is None or not rules.combat.initiative.opportunity_attacks:
        return state, []
    candidate = state.model_copy(deep=True)
    side, player = player_side(candidate), candidate.player_id
    outcomes: list[AttackOutcome] = []
    for c in combat.order:
        npc = candidate.actors[c.actor_id]
        current = candidate.combat
        if not can_act(candidate.actors[player]) or current is None:
            break
        if (
            c.actor_id in side
            or npc.location_id != scene
            or not can_act(npc)
            or not is_hostile(candidate, npc)
            or not can_react(current, c.actor_id)
        ):
            continue
        spec = AttackSpec(
            attacker_id=c.actor_id,
            targets=[TargetSpec(target_id=player)],
            weapon_id=wielded_weapon(candidate, npc),
        )
        try:
            rolled, commands = resolve(candidate, spec, rules, scene, attack_edge(candidate, spec))
        except RuleViolation as exc:
            notes.append(f"opportunity attack by {c.actor_id!r} dropped: {exc}")
            continue
        reacted = SetInitiative(combat=use_reaction(current, c.actor_id))
        candidate = apply_all(candidate, [*commands, reacted], rules)
        outcomes += rolled
    return candidate, outcomes


def end_commands(state: GameState, rules: CampaignRules, last: Combat | None) -> list[Command]:
    """The fight is over when nobody hostile here can fight (or the story ended it): it ends,
    and its rounds pass as game time (`round_seconds` each)."""
    scene = state.actors[state.player_id].location_id
    over = state.in_combat and (scene is None or not hostile_here(state, scene))
    commands: list[Command] = [SetCombat(in_combat=False)] if over else []
    if last is not None and (over or state.combat is None):
        commands.append(AdvanceTime(minutes=combat_minutes(last, rules)))
    return commands
