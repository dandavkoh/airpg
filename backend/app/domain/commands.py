"""Commands: every allowed state change of the P0 core loop (architecture §5, §7.4; TI-03).

Commands carry concrete values (ids, amounts); turning AI vocabulary such as magnitudes into
them is `app/ai/proposals.py`'s job. `apply` changes the state in place and raises
`RuleViolation` on a broken rule; callers apply to a copy and keep it only when every
command succeeded and `invariant_violations` is empty.
"""

from collections.abc import Container
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import (
    Actor,
    add_status_effect,
    change_health,
    finalize_turn,
    incapacitate,
    kill,
    max_health,
    preserve_health_ratio,
    remove_status_effect,
)
from app.domain.characters.gear import equip, equipped_items, unequip
from app.domain.characters.inventory import adjust_currency, transfer
from app.domain.characters.needs import (
    Direction,
    Magnitude,
    apply_need_change,
    default_need_bars,
)
from app.domain.characters.skills import SkillDefinition, SkillRegistry
from app.domain.characters.status_effects import StatusEffect
from app.domain.characters.ticks import advance_time
from app.domain.errors import RuleViolation
from app.domain.fields import Count
from app.domain.ids import Id
from app.domain.items.thing import Thing
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.progression import award_experience
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry
from app.domain.story.quests import Quest
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.region import Region, RegionStub


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Holder(_Command):
    kind: Literal["actor", "location", "container"]
    id: Id


class AddThing(_Command):
    type: Literal["add_thing"] = "add_thing"
    thing: Thing
    count: Count = 1
    holder: Holder


class MoveThing(_Command):
    """Move a whole stack, or part of it into a new stack `new_id` (a copy of the thing)."""

    type: Literal["move_thing"] = "move_thing"
    thing_id: Id
    count: Count
    source: Holder
    target: Holder
    new_id: Id | None = None


class RemoveThing(_Command):
    """Used up or destroyed; a stack that reaches 0 is gone, with its thing."""

    type: Literal["remove_thing"] = "remove_thing"
    thing_id: Id
    count: Count
    holder: Holder


class ChangeHealth(_Command):
    type: Literal["change_health"] = "change_health"
    actor_id: Id
    delta: float


class AddStatusEffect(_Command):
    type: Literal["add_status_effect"] = "add_status_effect"
    actor_id: Id
    effect: StatusEffect


class RemoveStatusEffect(_Command):
    type: Literal["remove_status_effect"] = "remove_status_effect"
    actor_id: Id
    effect_id: Id


class ChangeNeed(_Command):
    type: Literal["change_need"] = "change_need"
    actor_id: Id
    bar_id: Id
    direction: Direction
    magnitude: Magnitude


class ChangeCurrency(_Command):
    type: Literal["change_currency"] = "change_currency"
    actor_id: Id
    delta: int


class AwardXp(_Command):
    type: Literal["award_xp"] = "award_xp"
    actor_id: Id
    amount: float = Field(ge=0)
    capped: bool = True  # False only for amounts the rules compute (defeat XP)


class AddSkill(_Command):
    """A new skill in the campaign registry (FP-032); actors do not get it automatically."""

    type: Literal["add_skill"] = "add_skill"
    skill: SkillDefinition


class SetCondition(_Command):
    """Death or incapacitation (FP-037); a dead actor drops its inventory where it is."""

    type: Literal["set_condition"] = "set_condition"
    actor_id: Id
    outcome: Literal["dead", "incapacitated"]


class CountDownCorpses(_Command):
    """Once per committed turn: corpses count down and leave the scene at 0 (FP-037)."""

    type: Literal["count_down_corpses"] = "count_down_corpses"


class Equip(_Command):
    """Equip an inventory item (FP-043); without `slot` the first free slot of its type."""

    type: Literal["equip"] = "equip"
    actor_id: Id
    item_id: Id
    slot: Id | None = None


class Unequip(_Command):
    type: Literal["unequip"] = "unequip"
    actor_id: Id
    item_id: Id


class AddActor(_Command):
    type: Literal["add_actor"] = "add_actor"
    actor: Actor


class MoveActor(_Command):
    """`location_id=None` takes the actor offscreen; leaving also leaves the player's party."""

    type: Literal["move_actor"] = "move_actor"
    actor_id: Id
    location_id: Id | None


class AddLocation(_Command):
    type: Literal["add_location"] = "add_location"
    location: Location


class AddExit(_Command):
    type: Literal["add_exit"] = "add_exit"
    exit: Exit


class RemoveExit(_Command):
    type: Literal["remove_exit"] = "remove_exit"
    exit_id: Id


class UpdateLocation(_Command):
    """Replace a location record (same id), e.g. when a stub is expanded (FP-062)."""

    type: Literal["update_location"] = "update_location"
    location: Location


class AddRegion(_Command):
    type: Literal["add_region"] = "add_region"
    region: Region


class AddRegionStub(_Command):
    type: Literal["add_region_stub"] = "add_region_stub"
    stub: RegionStub


class RemoveRegionStub(_Command):
    """The pending region was generated; the stub's id lives on as the region's id."""

    type: Literal["remove_region_stub"] = "remove_region_stub"
    stub_id: Id


class VisitLocation(_Command):
    type: Literal["visit_location"] = "visit_location"
    location_id: Id


class AddHistory(_Command):
    type: Literal["add_history"] = "add_history"
    entry: HistoryEntry


class AdvanceTime(_Command):
    type: Literal["advance_time"] = "advance_time"
    minutes: int = Field(ge=0)


class AddQuest(_Command):
    type: Literal["add_quest"] = "add_quest"
    quest: Quest


class CompleteObjective(_Command):
    type: Literal["complete_objective"] = "complete_objective"
    quest_id: Id
    objective_id: Id


Command = Annotated[
    AddThing
    | MoveThing
    | RemoveThing
    | ChangeHealth
    | AddStatusEffect
    | RemoveStatusEffect
    | ChangeNeed
    | ChangeCurrency
    | AwardXp
    | AddSkill
    | SetCondition
    | CountDownCorpses
    | Equip
    | Unequip
    | AddActor
    | MoveActor
    | AddLocation
    | AddExit
    | RemoveExit
    | UpdateLocation
    | AddRegion
    | AddRegionStub
    | RemoveRegionStub
    | VisitLocation
    | AddHistory
    | AdvanceTime
    | AddQuest
    | CompleteObjective,
    Field(discriminator="type"),
]


def _missing(what: str, id: str) -> RuleViolation:
    return RuleViolation("unknown_reference", f"unknown {what} {id!r}")


def actor(state: GameState, actor_id: str) -> Actor:
    if actor_id not in state.actors:
        raise _missing("actor", actor_id)
    return state.actors[actor_id]


def held(state: GameState, holder: Holder) -> dict[str, int]:
    """The id -> count mapping of a holder."""
    if holder.kind == "actor":
        return actor(state, holder.id).inventory
    if holder.kind == "location":
        if holder.id not in state.locations:
            raise _missing("location", holder.id)
        return state.locations[holder.id].things
    thing = state.things.get(holder.id)
    if thing is None or not thing.is_container:
        raise _missing("container", holder.id)
    return thing.contents


def in_party(state: GameState, actor_id: str) -> bool:
    return actor_id in state.actors[state.player_id].party_member_ids


def _new(collection: Container[str], id: str, what: str) -> None:
    if id in collection:
        raise RuleViolation("duplicate_id", f"{what} {id!r} already exists")


def _equipped(state: GameState, holder: Holder) -> frozenset[str]:
    return equipped_items(state.actors[holder.id]) if holder.kind == "actor" else frozenset()


def apply(state: GameState, command: Command, rules: CampaignRules) -> None:
    """Apply one command in place; raises `RuleViolation` without a defined partial state
    (callers work on a copy)."""
    character = rules.character
    command = command.model_copy(deep=True)  # the state never shares objects with a command
    match command:
        case AddThing(thing=thing, count=count, holder=holder):
            _new(state.things, thing.id, "thing")
            target = held(state, holder)
            state.things[thing.id] = thing
            target[thing.id] = count
        case MoveThing(thing_id=thing_id, count=count, source=source, target=target, new_id=nid):
            if thing_id not in state.things:
                raise _missing("thing", thing_id)
            source_items = held(state, source)
            target_items = held(state, target)
            if source_items is target_items:
                raise RuleViolation("same_holder", "source and target are the same")
            if nid is not None and count < source_items.get(thing_id, 0):
                _new(state.things, nid, "thing")
                state.things[nid] = state.things[thing_id].model_copy(update={"id": nid})
            transfer(
                source_items,
                target_items,
                thing_id,
                count,
                new_id=nid,
                equipped=_equipped(state, source),
            )
        case RemoveThing(thing_id=thing_id, count=count, holder=holder):
            items = held(state, holder)
            available = items.get(thing_id)
            if available is None:
                raise _missing("thing", thing_id)
            if count > available:
                raise RuleViolation("invalid_quantity", f"only {available} of {thing_id!r} held")
            if count < available:
                items[thing_id] = available - count
            else:
                del items[thing_id]
                del state.things[thing_id]
                if holder.kind == "actor":
                    owner = state.actors[holder.id]
                    unequip(owner, thing_id)
                    owner.implants = {
                        slot: [i for i in ids if i != thing_id]
                        for slot, ids in owner.implants.items()
                    }
        case ChangeHealth(actor_id=actor_id, delta=delta):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is dead")
            change_health(target_actor, character, delta, external_modifiers(state, target_actor))
        case AddStatusEffect(actor_id=actor_id, effect=effect):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is dead")
            if any(e.id == effect.id for e in target_actor.status_effects):
                raise RuleViolation("duplicate_id", f"{actor_id} already has {effect.id!r}")
            add_status_effect(
                target_actor,
                character,
                effect,
                external_modifiers(state, target_actor),
            )
        case RemoveStatusEffect(actor_id=actor_id, effect_id=effect_id):
            target_actor = actor(state, actor_id)
            mods = external_modifiers(state, target_actor)
            if not remove_status_effect(target_actor, character, effect_id, mods):
                raise _missing("status effect", effect_id)
        case ChangeNeed(actor_id=actor_id, bar_id=bar_id, direction=d, magnitude=m):
            target_actor = actor(state, actor_id)
            party = in_party(state, actor_id)
            apply_need_change(
                target_actor,
                default_need_bars(),
                bar_id,
                d,
                m,
                in_party=party,
                was_in_party=target_actor.was_ever_in_party,
            )
        case ChangeCurrency(actor_id=actor_id, delta=delta):
            target_actor = actor(state, actor_id)
            target_actor.currency = adjust_currency(target_actor.currency, delta)
        case AwardXp(actor_id=actor_id, amount=amount, capped=capped):
            target_actor = actor(state, actor_id)
            others = list(state.actors.values())
            mods_by_actor = {a.id: external_modifiers(state, a) for a in others}
            award_experience(
                target_actor,
                character,
                amount,
                party=others,
                modifiers=mods_by_actor,
                capped=capped,
            )
        case AddSkill(skill=skill):
            if SkillRegistry(skills=state.skills).find(skill.label) or skill.id in state.skills:
                raise RuleViolation("skill_exists", f"skill {skill.label!r} exists")
            state.skills[skill.id] = skill
        case SetCondition(actor_id=actor_id, outcome=outcome):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is already dead")
            if outcome == "incapacitated":
                incapacitate(target_actor)
            else:
                if target_actor.location_id is None and target_actor.inventory:
                    raise RuleViolation("no_location", f"{actor_id} has nowhere to drop items")
                dropped = kill(target_actor, in_player_party=in_party(state, actor_id))
                target_actor.implants = {}  # they left the body with the inventory
                if target_actor.location_id is not None:
                    floor = state.locations[target_actor.location_id].things
                    for item_id, count in dropped.items():
                        floor[item_id] = count
        case CountDownCorpses():
            for a in state.actors.values():
                if finalize_turn(a) and a.location_id is not None:
                    a.previous_location_id, a.location_id = a.location_id, None
        case Equip(actor_id=actor_id, item_id=item_id, slot=slot):
            target_actor = actor(state, actor_id)
            gear_slot = state.things[item_id].gear_slot if item_id in state.things else None
            if gear_slot is None:
                raise RuleViolation("not_equippable", f"{item_id!r} cannot be equipped")
            before = max_health(target_actor, character, external_modifiers(state, target_actor))
            equip(target_actor, item_id, gear_slot, slot)
            after = max_health(target_actor, character, external_modifiers(state, target_actor))
            preserve_health_ratio(target_actor, before, after)
        case Unequip(actor_id=actor_id, item_id=item_id):
            target_actor = actor(state, actor_id)
            before = max_health(target_actor, character, external_modifiers(state, target_actor))
            if not unequip(target_actor, item_id):
                raise RuleViolation("not_equipped", f"{item_id!r} is not equipped")
            after = max_health(target_actor, character, external_modifiers(state, target_actor))
            preserve_health_ratio(target_actor, before, after)
        case AddActor(actor=new_actor):
            _new(state.actors, new_actor.id, "actor")
            state.actors[new_actor.id] = new_actor
        case MoveActor(actor_id=actor_id, location_id=location_id):
            target_actor = actor(state, actor_id)
            if location_id is not None and location_id not in state.locations:
                raise _missing("location", location_id)
            if target_actor.location_id != location_id:
                target_actor.previous_location_id = target_actor.location_id
                target_actor.location_id = location_id
            player = state.actors[state.player_id]
            if location_id != player.location_id and actor_id in player.party_member_ids:
                player.party_member_ids.remove(actor_id)
        case AddLocation(location=location):
            _new(state.locations, location.id, "location")
            state.locations[location.id] = location
        case AddExit(exit=exit):
            _new(state.exits, exit.id, "exit")
            if any(
                (e.from_location_id, e.to_location_id)
                == (exit.from_location_id, exit.to_location_id)
                for e in state.exits.values()
            ):
                raise RuleViolation("duplicate_exit", f"an exit to {exit.to_location_id!r} exists")
            state.exits[exit.id] = exit
        case RemoveExit(exit_id=exit_id):
            if state.exits.pop(exit_id, None) is None:
                raise _missing("exit", exit_id)
        case UpdateLocation(location=location):
            if location.id not in state.locations:
                raise _missing("location", location.id)
            state.locations[location.id] = location
        case AddRegion(region=region):
            _new(state.regions, region.id, "region")
            state.regions[region.id] = region
        case AddRegionStub(stub=stub):
            _new(state.region_stubs, stub.id, "region stub")
            _new(state.regions, stub.id, "region")
            state.region_stubs[stub.id] = stub
        case RemoveRegionStub(stub_id=stub_id):
            if state.region_stubs.pop(stub_id, None) is None:
                raise _missing("region stub", stub_id)
        case VisitLocation(location_id=location_id):
            if location_id not in state.locations:
                raise _missing("location", location_id)
            visited = state.locations[location_id]
            visited.visited, visited.last_visited = True, state.time
        case AddHistory(entry=entry):
            if any(h.id == entry.id for h in state.history):
                raise RuleViolation("duplicate_id", f"history entry {entry.id!r} exists")
            state.history.append(entry)
        case AdvanceTime(minutes=minutes):
            state.time = state.time.plus(minutes)
            needs = default_need_bars()
            for a in state.actors.values():
                if not a.is_dead:
                    party = in_party(state, a.id)
                    advance_time(
                        a,
                        character,
                        needs,
                        minutes,
                        in_party=party,
                        was_in_party=a.was_ever_in_party,
                        modifiers=external_modifiers(state, a),
                    )
        case AddQuest(quest=quest):
            _new(state.quests, quest.id, "quest")
            state.quests[quest.id] = quest
        case CompleteObjective(quest_id=quest_id, objective_id=objective_id):
            found = state.quests.get(quest_id)
            if found is None:
                raise _missing("quest", quest_id)
            objective = next((o for o in found.objectives if o.id == objective_id), None)
            if objective is None:
                raise _missing("objective", objective_id)
            if objective.completed:
                raise RuleViolation("already_completed", f"{objective_id!r} is already done")
            objective.completed = True
            found.completed = all(o.completed for o in found.objectives if not o.optional)
