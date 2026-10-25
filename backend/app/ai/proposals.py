"""The only path from AI output to the game state (backend/AGENTS.md §11, architecture §7.4).

Each `ProposedChange` is checked (references, rule bounds from `CampaignRules`), translated
into domain commands and applied to a copy of the state. A proposal that fails anywhere is
rejected with its reason and leaves no trace; the others are kept. The caller commits the
resulting state once per turn (TI-03).
"""

import logging
import math
from collections.abc import Collection, Iterable, Sequence
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.ai.schemas.background import NpcDetails
from app.ai.schemas.changes import (
    AnyChange,
    Combat,
    Condition,
    Consume,
    Currency,
    Damage,
    DangerLevel,
    DefeatedEnemy,
    Description,
    DispositionChange,
    Drop,
    Experience,
    FactionReputation,
    Heal,
    Hide,
    HostileToFriendly,
    ImplantInstalled,
    ImplantRemoved,
    ItemAppear,
    ItemUsed,
    ModuleInstalled,
    ModuleRemoved,
    Mystery,
    NeedChange,
    NewExit,
    NewSkill,
    NpcAppear,
    NpcArrival,
    NpcDeparture,
    ObjectiveCompleted,
    Party,
    PickUp,
    PlayerMoved,
    QuestReceived,
    Relationship,
    ScheduleEvent,
    SpellLearned,
    StatusGained,
    StatusLost,
    TimePassed,
    TrackerChange,
    Transfer,
    VehicleDeparts,
)
from app.ai.schemas.generation import (
    AbilityPlan,
    FactionPlan,
    LocationDetails,
    NpcPlan,
    RegionPlan,
    SpellPlan,
    StandingPlan,
    ThingPlan,
    VehiclePlan,
    VehicleStop,
)
from app.domain.characters.actor import Ability, Actor, Routine, max_health, new_actor
from app.domain.characters.attributes import Rating, default_attributes, rating_value
from app.domain.characters.dispositions import dispositions
from app.domain.characters.gear import default_gear_slots, equipped_items
from app.domain.characters.needs import default_need_bars, init_need_bars
from app.domain.characters.skills import SkillDefinition, SkillRegistry
from app.domain.characters.spells import ManaUsage, Spell
from app.domain.characters.status_effects import StatusEffect
from app.domain.combat import is_hostile
from app.domain.commands import (
    AddActor,
    AddExit,
    AddFaction,
    AddHistory,
    AddLocation,
    AddQuestOffer,
    AddRegion,
    AddRegionStub,
    AddScheduledEvent,
    AddSkill,
    AddStatusEffect,
    AddThing,
    AdjustDisposition,
    AdvanceTime,
    AwardXp,
    Befriend,
    ChangeCurrency,
    ChangeDisposition,
    ChangeHealth,
    ChangeNeed,
    ChangeStanding,
    ClaimQuestReward,
    Command,
    CompleteObjective,
    DepartVehicle,
    Equip,
    Holder,
    InstallImplant,
    InstallModule,
    LearnSpell,
    MoveActor,
    MoveThing,
    NoteMystery,
    QueueSpell,
    RemoveImplant,
    RemoveModule,
    RemoveStatusEffect,
    RemoveThing,
    RemoveTracker,
    SetCombat,
    SetCondition,
    SetPartyMember,
    SetRelationship,
    SetTracker,
    TryToHide,
    Unequip,
    UpdateActor,
    UpdateLocation,
    UpdateThing,
    VisitLocation,
    actor,
    apply,
    held,
    holder_of,
)
from app.domain.errors import RuleViolation
from app.domain.ids import new_id, slugify
from app.domain.items.handling import scene_of
from app.domain.items.rarity import roll_rarity, scale_attribute_bonuses
from app.domain.items.thing import Thing, ThingKind
from app.domain.naming import name_problems, normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.rules.progression import defeat_xp
from app.domain.state import GameState, invariant_violations
from app.domain.story.factions import Faction, FactionRelation
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.quests import (
    Objective,
    Quest,
    QuestDispositionChange,
    QuestDispositionReward,
    QuestRewards,
    completes,
    disposition_reward_delta,
)
from app.domain.story.trackers import Tracker, TrackerKind
from app.domain.world.clock import Segment
from app.domain.world.exits import Exit
from app.domain.world.location import GenerationHints, Location, StubInfo, VehicleInfo
from app.domain.world.region import (
    Region,
    RegionRelation,
    RegionStub,
    SeasonWeather,
    Weather,
    WeatherType,
)
from app.domain.world.scheduled_events import ScheduledEvent
from app.domain.world.time import GameTime
from app.domain.world.vehicles import DOCK_MINUTES, aboard
from app.domain.world.vehicles import vehicle as vehicle_info

log = logging.getLogger(__name__)

Change = AnyChange
_HEAL_FRACTION = {"small": 0.25, "medium": 0.5, "large": 0.75, "all": 1.0}
_CREATES = (ItemAppear, NpcAppear, QuestReceived, NewSkill)


class AppliedChange(BaseModel):
    change: Change
    commands: list[Command]


class RejectedChange(BaseModel):
    change: Change
    code: str
    reason: str


class ApplyResult(BaseModel):
    state: GameState
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []


def _reject(code: str, reason: str) -> RuleViolation:
    return RuleViolation(code, reason)


def _bounded(value: int, limit: int, what: str) -> None:
    if abs(value) > limit:
        raise _reject("out_of_range", f"{what} {value} exceeds the limit of {limit}")


def _here(state: GameState, at: str | None) -> str:
    """The scene the changes happen in: `at` (an event or offscreen action elsewhere), else
    the player's location."""
    location_id = at or state.actors[state.player_id].location_id
    if location_id is None:
        raise _reject("no_location", "the player is nowhere")
    if location_id not in state.locations:
        raise _reject("unknown_reference", f"unknown location {location_id!r}")
    return location_id


def _present(state: GameState, actor_id: str, at: str | None) -> Actor:
    a = actor(state, actor_id)
    if a.location_id != _here(state, at):
        raise _reject("not_present", f"{actor_id!r} is not at the current location")
    return a


def _npc(state: GameState, actor_id: str) -> Actor:
    a = actor(state, actor_id)
    if not a.is_npc:
        raise _reject("not_an_npc", f"{actor_id!r} is the player")
    return a


def module_command(
    state: GameState, base_id: str, module_id: str, slot_type: str | None = None
) -> InstallModule:
    """Install with fresh ids for the pieces split off stacked items."""
    taken = set(state.things)
    ids = []
    for thing_id in (base_id, module_id):
        name = state.things[thing_id].name if thing_id in state.things else thing_id
        ids.append(new_id(name, taken, "thing"))
        taken.add(ids[-1])
    return InstallModule(
        base_id=base_id,
        module_id=module_id,
        slot_type=slot_type,
        base_split_id=ids[0],
        module_split_id=ids[1],
    )


def _offer(state: GameState, change: QuestReceived, rules: CampaignRules) -> Quest:
    """FP-090: an offer with validated rewards; ids stay unique even for equal names
    (BUG-13)."""
    if change.giver_id is not None:
        actor(state, change.giver_id)
    _bounded(change.reward_currency, rules.max_currency_change, "reward currency")
    _bounded(change.reward_xp, rules.max_quest_xp, "reward XP")
    for rep in change.reward_reputation:
        if rep.faction_id not in state.factions:
            raise _reject("unknown_reference", f"unknown faction {rep.faction_id!r}")
    for disp in change.reward_dispositions:
        _npc(state, disp.actor_id)
    by_actor: dict[str, list[QuestDispositionChange]] = {}
    for disp in change.reward_dispositions:
        by_actor.setdefault(disp.actor_id, []).append(
            QuestDispositionChange(type=disp.kind, intensity=disp.intensity)
        )
    return Quest(
        id=new_id(change.name, {*state.quests, *state.quest_offers}, "quest"),
        name=change.name,
        description=change.description,
        giver_id=change.giver_id,
        secret_notes=change.secret_notes,
        objectives=[
            Objective(id=f"o{i}", description=text) for i, text in enumerate(change.objectives, 1)
        ],
        rewards=QuestRewards(
            currency=change.reward_currency,
            xp=change.reward_xp,
            items=list(change.reward_items),
            faction_reputation={r.faction_id: r.amount for r in change.reward_reputation},
            dispositions=[
                QuestDispositionReward(actor_id=a, changes=c) for a, c in by_actor.items()
            ],
        ),
    )


def reward_commands(state: GameState, quest: Quest) -> list[Command]:
    """The rewards of a quest that is being completed, given exactly once: the claim marks
    the quest and refuses a second time. Characters and factions that are gone are skipped
    (legacy warned and skipped)."""
    player = state.player_id
    rewards = quest.rewards
    commands: list[Command] = [ClaimQuestReward(quest_id=quest.id)]
    if rewards.currency:
        commands.append(ChangeCurrency(actor_id=player, delta=rewards.currency))
    if rewards.xp:
        commands.append(AwardXp(actor_id=player, amount=rewards.xp, capped=False))
    taken = set(state.things)
    for name in rewards.items:
        thing_id = new_id(name, taken, "thing")
        taken.add(thing_id)
        thing = Thing(id=thing_id, name=name[:80], description=name)
        commands.append(AddThing(thing=thing, holder=Holder(kind="actor", id=player)))
    commands += [
        ChangeStanding(faction_id=f, delta=amount)
        for f, amount in rewards.faction_reputation.items()
        if f in state.factions
    ]
    d = dispositions()
    for reward in rewards.dispositions:
        if reward.actor_id not in state.actors:
            continue
        for c in reward.changes:
            delta = disposition_reward_delta(c.intensity, d.typical_step, d.big_step)
            if delta:
                commands.append(
                    AdjustDisposition(
                        actor_id=reward.actor_id, target_id=player, kind=c.type, delta=delta
                    )
                )
    return commands


def _tracker(state: GameState, change: TrackerChange, rules: CampaignRules) -> Command:
    """FP-053: typed values; a countdown stores its deadline (legacy displayed remaining
    time from an absolute deadline as well)."""
    fields: dict[str, object] = {
        k: v
        for k, v in {
            "value": change.value,
            "total": change.total,
            "text": change.text,
            "hidden_from_player": change.hidden_from_player,
            "description": change.description,
            "note": change.note,
        }.items()
        if v is not None
    }
    if change.minutes is not None:
        fields["until"] = state.time.plus(change.minutes)
    if change.action == "remove" or change.action == "update":
        if change.tracker_id is None or change.tracker_id not in state.trackers:
            raise _reject("unknown_reference", f"unknown tracker {change.tracker_id!r}")
        if change.action == "remove":
            return RemoveTracker(tracker_id=change.tracker_id)
        current = state.trackers[change.tracker_id]
        data = current.model_dump() | fields | {"updated": state.time}
    else:
        if change.name is None or change.kind is None:
            raise _reject("invalid", "a new tracker needs a name and a kind")
        if len(state.trackers) >= rules.max_trackers:
            raise _reject("too_many_trackers", f"at most {rules.max_trackers} trackers")
        if any(normalize(t.name) == normalize(change.name) for t in state.trackers.values()):
            raise _reject("duplicate", f"a tracker {change.name!r} exists")
        data = fields | {
            "id": new_id(change.name, state.trackers, "tracker"),
            "name": change.name,
            "kind": change.kind,
            "updated": state.time,
        }
    tracker = Tracker.model_validate(data)
    if tracker.kind is TrackerKind.PERCENTAGE and not 0 <= (tracker.value or 0) <= 100:
        raise _reject("out_of_range", "a percentage is 0..100")
    if tracker.kind is TrackerKind.PROGRESS and (tracker.value or 0) > (tracker.total or 0):
        raise _reject("out_of_range", "progress cannot exceed its total")
    return SetTracker(tracker=tracker)


def _witnesses(state: GameState, at: str | None) -> set[str]:
    """Factions that saw what happened (legacy `faction_reputation_change`): the player's,
    the party's and those of the characters at the scene."""
    player = state.actors[state.player_id]
    here = _here(state, at)
    seen = [player, *(state.actors[m] for m in player.party_member_ids)]
    seen += [a for a in state.actors.values() if a.location_id == here and not a.is_dead]
    return {a.faction_id for a in seen if a.faction_id}


def _move(state: GameState, thing_id: str, count: int, source: Holder, target: Holder) -> Command:
    available = held(state, source).get(thing_id)
    if available is None:
        raise _reject("unknown_reference", f"{thing_id!r} is not held by {source.id!r}")
    partial = count < available
    split = new_id(state.things[thing_id].name, state.things, "thing") if partial else None
    return MoveThing(thing_id=thing_id, count=count, source=source, target=target, new_id=split)


def _let_go(state: GameState, holder: Holder, thing_id: str) -> list[Command]:
    """An equipped item that leaves its owner in the story (robbed, disarmed, dropped) is
    unequipped first; the player moving it by hand still has to unequip it."""
    if holder.kind != "actor" or thing_id not in equipped_items(actor(state, holder.id)):
        return []
    return [Unequip(actor_id=holder.id, item_id=thing_id)]


def _player_moved(state: GameState, change: PlayerMoved, at: str | None) -> list[Command]:
    """Like a move (`CampaignService._arrive`) without its AI calls; a stub destination is
    expanded by the caller after the changes."""
    here = _here(state, at)
    player = _present(state, state.player_id, at)
    if change.location_id == here:
        raise _reject("invalid_action", "the player is already there")
    if change.location_id not in state.locations:
        raise _reject("unknown_reference", f"unknown location {change.location_id!r}")
    unique = dict.fromkeys(change.companion_ids)
    companions = [_npc(state, _present(state, c, at).id).id for c in unique]
    return [
        VisitLocation(location_id=here, mode="leave"),
        MoveActor(actor_id=player.id, location_id=change.location_id),
        *[MoveActor(actor_id=c, location_id=change.location_id) for c in companions],
        VisitLocation(location_id=change.location_id),
    ]


def _round(x: float) -> int:
    """JavaScript `Math.round` (halves up), as legacy computed these amounts."""
    return math.floor(x + 0.5)


def _damage(state: GameState, a: Actor, severity: str) -> int:
    """Legacy `Events._severityToDamage`: scales with the location level."""
    location = state.locations.get(a.location_id or "")
    medium = max(1, _round(8 + (location.base_level if location else a.level) * 2))
    return {"low": max(1, _round(medium * 0.25)), "medium": medium, "high": _round(medium * 1.75)}[
        severity
    ]


def to_commands(
    state: GameState, change: Change, rules: CampaignRules, at: str | None = None
) -> list[Command]:
    """Checks references and bounds; raises `RuleViolation` with a stable code. `at` is the
    scene location when it is not the player's (events, offscreen actions)."""
    player = state.player_id
    match change:
        case ItemAppear():
            _bounded(change.quantity, rules.max_item_quantity, "quantity")
            if change.actor_id is not None:
                _present(state, change.actor_id, at)
                if change.kind is ThingKind.SCENERY:
                    raise _reject("invalid_holder", "scenery cannot be carried")
                holder = Holder(kind="actor", id=change.actor_id)
            else:
                holder = Holder(kind="location", id=_here(state, at))
            thing = Thing(
                id=new_id(change.name, state.things, "thing"),
                name=change.name,
                description=change.description,
                kind=change.kind,
            )
            return [AddThing(thing=thing, count=change.quantity, holder=holder)]
        case PickUp():
            _present(state, change.actor_id, at)
            source = Holder(kind="location", id=_here(state, at))
            target = Holder(kind="actor", id=change.actor_id)
            return [_move(state, change.thing_id, change.quantity, source, target)]
        case Drop():
            _present(state, change.actor_id, at)
            source = Holder(kind="actor", id=change.actor_id)
            target = Holder(kind="location", id=_here(state, at))
            move = _move(state, change.thing_id, change.quantity, source, target)
            return [*_let_go(state, source, change.thing_id), move]
        case Transfer():
            _present(state, change.from_actor_id, at)
            _present(state, change.to_actor_id, at)
            source = Holder(kind="actor", id=change.from_actor_id)
            target = Holder(kind="actor", id=change.to_actor_id)
            move = _move(state, change.thing_id, change.quantity, source, target)
            return [*_let_go(state, source, change.thing_id), move]
        case Consume():
            holder = holder_of(state, change.thing_id)
            return [RemoveThing(thing_id=change.thing_id, count=change.quantity, holder=holder)]
        case Damage():
            amount = _damage(state, actor(state, change.actor_id), change.severity)
            return [ChangeHealth(actor_id=change.actor_id, delta=-amount)]
        case Heal():
            maximum = max_health(actor(state, change.actor_id), rules.character)
            amount = max(1, _round(maximum * _HEAL_FRACTION[change.magnitude]))
            return [ChangeHealth(actor_id=change.actor_id, delta=amount)]
        case StatusGained():
            a = actor(state, change.actor_id)
            if change.minutes is not None:
                if change.minutes < 1:
                    raise _reject("out_of_range", "a status effect lasts at least 1 minute")
                _bounded(change.minutes, rules.max_status_minutes, "duration")
            effect = StatusEffect(
                id=new_id(change.name, {e.id for e in a.status_effects}, "effect"),
                name=change.name,
                description=change.description or change.name,
                remaining_minutes=change.minutes,
            )
            return [AddStatusEffect(actor_id=a.id, effect=effect)]
        case StatusLost():
            return [RemoveStatusEffect(actor_id=change.actor_id, effect_id=change.effect_id)]
        case NeedChange():
            return [
                ChangeNeed(
                    actor_id=change.actor_id,
                    bar_id=change.bar_id,
                    direction=change.direction,
                    magnitude=change.magnitude,
                )
            ]
        case Currency():
            _bounded(change.amount, rules.max_currency_change, "currency change")
            return [ChangeCurrency(actor_id=player, delta=change.amount)]
        case Experience():
            _bounded(change.amount, int(rules.character.max_xp_per_event), "XP")
            return [AwardXp(actor_id=player, amount=change.amount)]
        case ItemUsed():
            user = _present(state, change.target_actor_id, at)
            if user.is_dead:
                raise _reject("actor_dead", f"{user.id!r} is dead")
            holder = holder_of(state, change.thing_id)
            if holder.kind == "actor":
                _present(state, holder.id, at)
            elif holder.kind == "location" and holder.id != _here(state, at):
                raise _reject("not_present", f"{change.thing_id!r} is not here")
            effects = state.things[change.thing_id].effects_on_target
            if not effects:
                raise _reject("no_effect", f"{change.thing_id!r} has no effect on a target")
            commands: list[Command] = []
            for effect in effects:  # using it again refreshes the effect
                if any(e.id == effect.id for e in user.status_effects):
                    commands.append(RemoveStatusEffect(actor_id=user.id, effect_id=effect.id))
                commands.append(AddStatusEffect(actor_id=user.id, effect=effect))
            return commands
        case DefeatedEnemy():
            enemy = _npc(state, change.actor_id)
            if (
                enemy.location_id not in (_here(state, at), None)
                or enemy.id in state.actors[player].party_member_ids
            ):
                raise _reject("invalid_action", f"{enemy.id!r} is no enemy here")
            return [AwardXp(actor_id=player, amount=defeat_xp(enemy.level), capped=False)]
        case Condition():
            subject = actor(state, change.actor_id)
            return [SetCondition(actor_id=subject.id, outcome=change.outcome)]
        case Combat():
            return [SetCombat(in_combat=change.state == "started")]
        case VehicleDeparts():
            here = _here(state, at)
            docked = vehicle_info(state, change.vehicle_id).current_destination_id
            if aboard(state, here) != change.vehicle_id and here != docked:
                raise _reject("not_present", f"{change.vehicle_id!r} is not here")
            _bounded(change.travel_minutes, rules.max_travel_minutes, "travel minutes")
            return [
                DepartVehicle(
                    vehicle_id=change.vehicle_id,
                    destination_id=change.destination_id,
                    minutes=max(1, change.travel_minutes),
                )
            ]
        case DangerLevel():
            loc = state.locations[_here(state, at)]
            return [UpdateLocation(location=loc.model_copy(update={"danger_level": change.level}))]
        case Mystery():
            return [
                NoteMystery(
                    box_id=change.box_id,
                    name=change.name,
                    text=change.text,
                    thread=change.thread,
                    resolved=change.resolved,
                )
            ]
        case Hide():
            npc = _npc(state, _present(state, change.actor_id, at).id)
            return [TryToHide(actor_id=npc.id)]
        case DispositionChange():
            npc = _npc(state, change.actor_id)
            return [
                ChangeDisposition(
                    actor_id=npc.id,
                    target_id=player,
                    kind=change.kind,
                    direction=change.direction.value,
                )
            ]
        case HostileToFriendly():
            npc = _npc(state, change.actor_id)
            if not is_hostile(state, npc):
                raise _reject("invalid_action", f"{npc.id!r} is not hostile")
            return [Befriend(actor_id=npc.id)]
        case Relationship():
            return [
                SetRelationship(
                    actor_id=change.actor_id, target_id=change.target_id, label=change.label
                )
            ]
        case FactionReputation():
            if change.faction_id not in state.factions:
                raise _reject("unknown_reference", f"unknown faction {change.faction_id!r}")
            if change.faction_id not in _witnesses(state, at):
                raise _reject("not_witnessed", f"nobody of {change.faction_id!r} saw it")
            amount = rules.faction_reputation_steps[change.size]
            delta = amount if change.direction.value == "increase" else -amount
            return [ChangeStanding(faction_id=change.faction_id, delta=delta)]
        case ModuleInstalled() | ModuleRemoved():
            owner = _present(state, change.actor_id, at)
            for thing_id in (change.base_id, change.module_id):
                holder = holder_of(state, thing_id)
                mine = holder in (
                    Holder(kind="actor", id=owner.id),
                    Holder(kind="location", id=_here(state, at)),
                )
                if not mine:
                    raise _reject("not_held", f"{owner.id!r} cannot reach {thing_id!r}")
            if isinstance(change, ModuleRemoved):
                return [RemoveModule(base_id=change.base_id, module_id=change.module_id)]
            return [module_command(state, change.base_id, change.module_id)]
        case ImplantInstalled():
            _present(state, change.actor_id, at)
            return [
                InstallImplant(
                    actor_id=change.actor_id,
                    item_id=change.item_id,
                    capacity=rules.implant_capacity,
                )
            ]
        case ImplantRemoved():
            _present(state, change.actor_id, at)
            return [RemoveImplant(actor_id=change.actor_id, item_id=change.item_id)]
        case SpellLearned():
            learner = _present(state, change.actor_id, at)
            spell = Spell(
                id=new_id(
                    change.name, {s.id for s in [*learner.spells, *learner.pending_spells]}, "spell"
                ),
                name=change.name,
                description=change.description,
                mana_usage=ManaUsage(change.mana_usage),
                effect_summary=change.effect_summary,
            )
            full = rules.max_spells and len(learner.spells) >= rules.max_spells
            if learner.id == state.player_id and full and rules.forget_to_learn:
                return [QueueSpell(actor_id=learner.id, spell=spell)]  # the player chooses
            return [LearnSpell(actor_id=learner.id, spell=spell)]
        case Party():
            npc = _npc(state, change.actor_id)
            if change.action == "join":
                _present(state, npc.id, at)
                if is_hostile(state, npc):
                    raise _reject("invalid_action", f"{npc.id!r} is hostile")
            return [SetPartyMember(actor_id=npc.id, member=change.action == "join")]
        case NewSkill():
            if change.attribute is not None and change.attribute not in default_attributes():
                raise _reject("unknown_reference", f"unknown attribute {change.attribute!r}")
            skill = SkillDefinition(
                id=new_id(change.name, state.skills, "skill"),
                label=change.name,
                description=change.description,
                attribute=change.attribute,
            )
            return [AddSkill(skill=skill)]
        case NpcAppear():
            taken = [a.name for a in state.actors.values()]
            if problems := name_problems("npc", [change.name], taken, state.language):
                # FP-089, whatever proposed it: events and offscreen turns get no repair prompt
                code = "duplicate" if "already used" in problems[0] else "banned_name"
                raise _reject(code, problems[0])
            here = _here(state, at)
            npc = new_actor(
                rules.character,
                SkillRegistry(skills=state.skills),
                id=new_id(change.name, state.actors, "npc"),
                name=change.name,
                is_npc=True,
                level=min(state.locations[here].base_level, rules.character.max_level),
            )
            npc.description, npc.short_description = change.description, change.short_description
            npc.aliases = _aliases(change.name, change.aliases)
            npc.is_hostile, npc.location_id = change.is_hostile, here
            npc.sketch = True  # B8-09: the background job `flesh_out` completes it
            init_need_bars(npc, default_need_bars())
            return [AddActor(actor=npc)]
        case NpcArrival():
            npc = _npc(state, change.actor_id)
            if npc.is_dead or npc.location_id == _here(state, at):
                raise _reject("invalid_action", f"{npc.id!r} cannot arrive here")
            return [MoveActor(actor_id=npc.id, location_id=_here(state, at))]
        case NpcDeparture():
            npc = _present(state, change.actor_id, at)
            _npc(state, npc.id)
            if change.location_id == _here(state, at):
                raise _reject("invalid_action", "a departure needs another destination")
            if change.location_id is not None and change.location_id not in state.locations:
                raise _reject("unknown_reference", f"unknown location {change.location_id!r}")
            return [MoveActor(actor_id=npc.id, location_id=change.location_id)]
        case PlayerMoved():
            return _player_moved(state, change, at)
        case NewExit():
            return _new_exit(state, change, rules, at)
        case TimePassed():
            _bounded(change.minutes, rules.max_minutes_per_turn, "minutes")
            return [AdvanceTime(minutes=change.minutes)]
        case QuestReceived():
            return [AddQuestOffer(quest=_offer(state, change, rules))]
        case ObjectiveCompleted():
            done = CompleteObjective(quest_id=change.quest_id, objective_id=change.objective_id)
            quest = state.quests.get(change.quest_id)
            if quest and not quest.completed and completes(quest, change.objective_id):
                return [done, *reward_commands(state, quest)]
            return [done]
        case TrackerChange():
            return [_tracker(state, change, rules)]
        case Description():
            here = _here(state, at)
            if change.target_id == here:
                loc = state.locations[here]
                return [
                    UpdateLocation(
                        location=loc.model_copy(update={"description": change.description})
                    )
                ]
            if scene_of(state, holder_of(state, change.target_id)) != here:
                raise _reject("not_present", f"{change.target_id!r} is not here")
            thing = state.things[change.target_id]
            return [UpdateThing(thing=thing.model_copy(update={"description": change.description}))]
        case ScheduleEvent():
            if (change.in_minutes is None) == (change.at is None):
                raise _reject("invalid", "give exactly one of in_minutes and at")
            now = state.time.total_minutes
            due = now + change.in_minutes if change.in_minutes is not None else 0
            if change.at is not None:
                due = change.at.total_minutes
            if due <= now:
                raise _reject("not_in_future", "a scheduled event must be in the future")
            _bounded(due - now, rules.max_schedule_minutes, "minutes ahead")
            place = state.locations.get(change.location_id)
            if place is None or place.is_stub:
                raise _reject("unknown_reference", f"no explored location {change.location_id!r}")
            event = ScheduledEvent(
                id=new_id(f"event-{change.event[:30]}", state.scheduled_events, "event"),
                event=change.event,
                location_id=place.id,
                region_id=place.region_id if place.region_id in state.regions else None,
                due=GameTime.from_total_minutes(due),
                created=state.time,
            )
            return [AddScheduledEvent(event=event)]
    raise AssertionError(f"unhandled change {change!r}")  # pragma: no cover


def exit_between(state: GameState, origin: str, target: str, name: str, minutes: int) -> Exit:
    return Exit(
        id=new_id(f"{origin}-to-{target}", state.exits, "exit"),
        from_location_id=origin,
        to_location_id=target,
        name=name,
        travel_minutes=minutes,
    )


def _new_exit(
    state: GameState, change: NewExit, rules: CampaignRules, at: str | None
) -> list[Command]:
    _bounded(change.travel_minutes, rules.max_travel_minutes, "travel minutes")
    here = _here(state, at)
    origin = state.locations[here]
    target_id = change.to_location_id
    if target_id is None:
        stub = Location(
            id=new_id(change.name, state.locations, "location"),
            name=change.name,
            short_description=change.description,
            region_id=origin.region_id,
            base_level=origin.base_level,
            is_stub=True,
            stub=StubInfo(origin_location_id=here, short_description=change.description),
        )
        forward = exit_between(state, here, stub.id, change.name, change.travel_minutes)
        return [AddLocation(location=stub), AddExit(exit=forward)]
    if target_id == here or target_id not in state.locations:
        raise _reject("unknown_reference", f"no other location {target_id!r}")
    target = state.locations[target_id]
    forward = exit_between(state, here, target_id, change.name, change.travel_minutes)
    commands: list[Command] = [AddExit(exit=forward)]
    if not target.is_stub and not any(
        (e.from_location_id, e.to_location_id) == (target_id, here) for e in state.exits.values()
    ):
        taken = {*state.exits, forward.id}
        back = forward.model_copy(
            update={
                "id": new_id(f"{target_id}-to-{here}", taken, "exit"),
                "from_location_id": target_id,
                "to_location_id": here,
                "name": origin.name,
            }
        )
        commands.append(AddExit(exit=back))
    return commands


def apply_changes(
    state: GameState, changes: Sequence[Change], rules: CampaignRules, at: str | None = None
) -> ApplyResult:
    """Applies what is valid, one proposal at a time on a copy; never mutates `state`. `at`:
    the scene location when it is not the player's."""
    result = ApplyResult(state=state)
    created = 0
    defeated: set[str] = set()
    any_defeat = any(isinstance(c, DefeatedEnemy) for c in changes)
    for index, change in enumerate(changes):
        try:
            if change in changes[:index]:
                raise _reject("duplicate", "the same change was already proposed")
            if isinstance(change, Experience) and any_defeat:
                # legacy: accomplishment XP is skipped in a turn with a defeat
                raise _reject("superseded_by_defeat", "defeat XP replaces this award")
            if isinstance(change, DefeatedEnemy):
                if change.actor_id in defeated:
                    raise _reject("duplicate", f"{change.actor_id!r} was already defeated")
                defeated.add(change.actor_id)
            if isinstance(change, _CREATES) or (
                isinstance(change, NewExit) and change.to_location_id is None
            ):
                created += 1
                if created > rules.max_new_entities_per_turn:
                    raise _reject("too_many_new_entities", "new-entity limit per turn reached")
            # ponytail: one deep copy per proposal; batch per turn if large states make it slow
            candidate = result.state.model_copy(deep=True)
            commands = to_commands(candidate, change, rules, at)
            for command in commands:
                apply(candidate, command, rules)
            if problems := invariant_violations(candidate):
                raise _reject("invariant_violation", "; ".join(problems[:5]))
        except (RuleViolation, ValidationError) as exc:
            code = exc.code if isinstance(exc, RuleViolation) else "invalid"
            reason = str(exc)[:500]
            log.info("change_rejected", extra={"change_type": change.type, "code": code})
            result.rejected.append(RejectedChange(change=change, code=code, reason=reason))
            continue
        result.state = candidate
        result.applied.append(AppliedChange(change=change, commands=commands))
    return result


# --- generation (FP-060, FP-061, FP-062, FP-080, FP-089) -----------------------------------
# Generated content is applied all-or-nothing: a stub stays a stub when anything fails.


class _Ids:
    """Fresh ids for one batch of commands (the state does not hold them yet)."""

    def __init__(self, *taken: Iterable[str]) -> None:
        self.taken: set[str] = set().union(*taken)

    def __call__(self, name: str, fallback: str) -> str:
        fresh = new_id(name, self.taken, fallback)
        self.taken.add(fresh)
        return fresh


def _aliases(name: str, aliases: Sequence[str]) -> list[str]:
    """Distinct aliases other than the name itself (legacy `npc-generate-aliases`)."""
    seen = {normalize(name)}
    kept = []
    for alias in aliases:
        if normalize(alias) not in seen:
            seen.add(normalize(alias))
            kept.append(alias)
    return kept


def _level(base: int, relative: int, rules: CampaignRules) -> int:
    return max(1, min(rules.character.max_level, base + relative))


def _faction(state: GameState, name: str | None) -> str | None:
    if name is None or normalize(name) in {"", "none"}:
        return None
    for f in state.factions.values():
        if normalize(name) in {normalize(f.name), f.id}:
            return f.id
    raise _reject("unknown_reference", f"unknown faction {name!r}")


def _slot_types() -> set[str]:
    return {s.type for s in default_gear_slots().values()}


def _thing(plan: ThingPlan, id: str, level: int, rng: Rng) -> Thing:
    slot = slugify(plan.gear_slot) if plan.gear_slot else None
    if slot is not None and slot not in _slot_types():
        raise _reject("unknown_reference", f"unknown gear slot {plan.gear_slot!r}")
    if unknown := set(plan.attribute_bonuses) - set(default_attributes()):
        raise _reject("unknown_reference", f"unknown attributes {sorted(unknown)}")
    item = plan.kind is ThingKind.ITEM
    rarity = roll_rarity(rng).label if item else None
    gear = slot if item else None
    return Thing(
        id=id,
        name=plan.name,
        kind=plan.kind,
        description=plan.description,
        short_description=plan.short_description,
        item_type=plan.item_type,
        gear_slot=gear,
        value=plan.value,
        weight=plan.weight,
        level=level,
        relative_level=plan.relative_level,
        rarity=rarity,
        # FP-080: only gear carries bonuses (legacy prompt rule), scaled by rarity and level
        attribute_bonuses=scale_attribute_bonuses(plan.attribute_bonuses, rarity, level, rng)
        if gear
        else {},
    )


def _new_npc(
    state: GameState, plan: NpcPlan, id: str, level: int, location_id: str, rules: CampaignRules
) -> Actor:
    unknown = set(plan.attributes) - set(default_attributes())
    if unknown:
        raise _reject("unknown_reference", f"unknown attributes {sorted(unknown)}")
    npc = new_actor(
        rules.character,
        SkillRegistry(skills=state.skills),
        id=id,
        name=plan.name,
        is_npc=True,
        level=level,
    )
    for attribute in npc.attributes:
        rating = plan.attributes.get(attribute, Rating.AVERAGE)
        npc.attributes[attribute] = rating_value(rating, state.rng)
    npc.health = max_health(npc, rules.character)
    npc.description, npc.short_description = plan.description, plan.short_description
    npc.aliases = _aliases(plan.name, plan.aliases)
    npc.class_name, npc.race, npc.gender = plan.class_name, plan.race, plan.gender
    npc.faction_id, npc.is_hostile = _faction(state, plan.faction), plan.is_hostile
    npc.currency, npc.location_id = plan.currency, location_id
    npc.personality.goals = list(plan.goals)
    npc.important = plan.important
    places = _region_places(state, state.locations[location_id].region_id, location_id)
    schedule = {  # an invented place is dropped: routines are optional (NF-14, B8 smoke)
        Segment(seg): places[normalize(name)]
        for seg, name in plan.routine.items()
        if normalize(name) in places
    }
    if schedule:
        npc.routine = Routine(schedule=schedule)
    init_need_bars(npc, default_need_bars())
    _give_powers(npc, plan.abilities, plan.spells, rules)
    return npc


def _give_powers(
    npc: Actor, abilities: Sequence[AbilityPlan], spells: Sequence[SpellPlan], rules: CampaignRules
) -> None:
    """A new character's abilities (at most `abilities_per_level` per level, like the player)
    and spells, each name once. Extra ones are dropped, not refused: the character stands."""
    most = rules.abilities_per_level * npc.level
    names = {normalize(a.name) for a in npc.abilities}
    for ability in abilities:
        if len(npc.abilities) < most and normalize(ability.name) not in names:
            names.add(normalize(ability.name))
            npc.abilities.append(Ability(**ability.model_dump()))
    names = {normalize(s.name) for s in npc.spells}
    for spell in spells:
        if normalize(spell.name) in names:
            continue
        names.add(normalize(spell.name))
        npc.spells.append(
            Spell(
                id=new_id(spell.name, {s.id for s in npc.spells}, "spell"),
                name=spell.name,
                description=spell.description,
                mana_usage=ManaUsage(spell.mana_usage),
                effect_summary=spell.effect_summary,
            )
        )


def _region_places(state: GameState, region_id: str, here: str) -> dict[str, str]:
    """Normalized name -> id of the places a routine may name (NF-14)."""
    places = {
        normalize(loc.name): loc.id
        for loc in state.locations.values()
        if loc.region_id == region_id
    }
    places[normalize(state.locations[here].name)] = here
    return places


def _exit(ids: _Ids, origin: Location, target: Location, minutes: int) -> Exit:
    return Exit(
        id=ids(f"{origin.id}-to-{target.id}", "exit"),
        from_location_id=origin.id,
        to_location_id=target.id,
        name=target.name,
        travel_minutes=minutes,
    )


def _known_region_place(
    state: GameState, name: str, region_id: str, entrance: Location | None
) -> str | None:
    """Where a region exit to an existing region leads (legacy `connectExistingRegion`, which
    let the AI choose with an extra call): back to the place this region was entered from, else
    the region's entrance; a pending region by its entrance stub. None for a new region."""
    key = normalize(name)
    for stub in state.region_stubs.values():
        if normalize(stub.name) == key and stub.id != region_id:
            return stub.entrance_stub_id
    origin_id = entrance.stub.origin_location_id if entrance and entrance.stub else None
    came_from = state.locations.get(origin_id or "")
    for region in sorted(state.regions.values(), key=lambda r: r.id):
        if normalize(region.name) != key or region.id == region_id:
            continue
        if came_from is not None and came_from.region_id == region.id:
            return came_from.id
        inside = sorted(loc.id for loc in state.locations.values() if loc.region_id == region.id)
        return region.entrance_location_id or (inside[0] if inside else None)
    return None


def _region_entry(
    state: GameState,
    ids: _Ids,
    stub_ids: _Ids,
    origin: Location,
    *,
    name: str,
    description: str,
    relation: RegionRelation,
    relative_level: int,
    minutes: int,
    rules: CampaignRules,
) -> list[Command]:
    """A pending region and the stub location that leads into it from `origin`."""
    stub_id = stub_ids(name, "region")
    region = state.regions.get(origin.region_id)
    entrance = Location(
        id=ids(name, "location"),
        name=name,
        short_description=description,
        region_id=stub_id,
        base_level=_level(origin.base_level, relative_level, rules),
        is_stub=True,
        stub=StubInfo(
            origin_location_id=origin.id,
            region_stub_id=stub_id,
            short_description=description,
            relative_level=relative_level,
        ),
    )
    within = relation is RegionRelation.WITHIN
    stub = RegionStub(
        id=stub_id,
        name=name,
        description=description,
        relation=relation,
        relative_level=relative_level,
        source_region_id=origin.region_id,
        parent_region_id=origin.region_id if within else region and region.parent_region_id,
        entrance_stub_id=entrance.id,
        exit_location_id=origin.id,
        travel_minutes=minutes,
    )
    return [AddRegionStub(stub=stub), AddLocation(location=entrance)]


def faction_problems(
    state: GameState,
    factions: Sequence[FactionPlan],
    standings: Sequence[StandingPlan],
    wanted: int,
    rules: CampaignRules,
) -> list[str]:
    """New factions (at most `wanted`), their relations and the player's starting standings
    (legacy `InitialFactionStandings`: every value within `starting_reputation`)."""
    problems = []
    if len(factions) > wanted:
        problems.append(f"create at most {wanted} new factions")
    known = {normalize(f.name) for f in state.factions.values()}
    for f in factions:
        if normalize(f.name) in known:
            problems.append(f"faction name {f.name!r} is already used; choose a different name")
        known.add(normalize(f.name))
    for f in factions:
        for r in f.relations:
            if normalize(r.faction) not in known or normalize(r.faction) == normalize(f.name):
                problems.append(f"faction {f.name!r}: unknown related faction {r.faction!r}")
    low, high = rules.starting_reputation
    seen: set[str] = set()
    for standing in standings:
        key = normalize(standing.faction)
        if key not in known:
            problems.append(f"standing for unknown faction {standing.faction!r}")
        elif key in seen:
            problems.append(f"standing for {standing.faction!r} given twice")
        if not low <= standing.reputation <= high:
            problems.append(f"standing for {standing.faction!r} must be within {low}..{high}")
        seen.add(key)
    return problems


def faction_commands(
    state: GameState, factions: Sequence[FactionPlan], standings: Sequence[StandingPlan]
) -> list[Command]:
    """AddFaction for the new factions, then the player's starting standings."""
    ids = _Ids(state.factions)
    by_name = {normalize(f.name): f.id for f in state.factions.values()}
    for f in factions:
        by_name[normalize(f.name)] = ids(f.name, "faction")
    commands: list[Command] = []
    for f in factions:
        commands.append(
            AddFaction(
                faction=Faction(
                    id=by_name[normalize(f.name)],
                    name=f.name,
                    short_description=f.short_description,
                    description=f.description,
                    home_region=f.home_region,
                    violence_level=f.violence_level,
                    tags=list(f.tags),
                    goals=list(f.goals),
                    relations={
                        by_name[normalize(r.faction)]: FactionRelation(status=r.status)
                        for r in f.relations
                    },
                )
            )
        )
    commands += [
        ChangeStanding(faction_id=by_name[normalize(s.faction)], delta=s.reputation)
        for s in standings
        if s.reputation
    ]
    return commands


def draft_faction_problems(factions: Sequence[FactionPlan]) -> list[str]:
    """A world profile's drafted factions (FP-150): distinct names, relations among them."""
    problems = []
    known: set[str] = set()
    for f in factions:
        if normalize(f.name) in known:
            problems.append(f"faction name {f.name!r} is used twice; choose a different name")
        known.add(normalize(f.name))
    for f in factions:
        for r in f.relations:
            if normalize(r.faction) not in known or normalize(r.faction) == normalize(f.name):
                problems.append(f"faction {f.name!r}: unknown related faction {r.faction!r}")
    return problems


def draft_factions(factions: Sequence[FactionPlan]) -> list[Faction]:
    """Drafted factions with fresh ids; relations by name become relations by id."""
    ids = _Ids()
    by_name = {normalize(f.name): ids(f.name, "faction") for f in factions}
    return [
        Faction(
            id=by_name[normalize(f.name)],
            name=f.name,
            short_description=f.short_description,
            description=f.description,
            home_region=f.home_region,
            violence_level=f.violence_level,
            tags=list(f.tags),
            goals=list(f.goals),
            relations={
                by_name[normalize(r.faction)]: FactionRelation(status=r.status) for r in f.relations
            },
        )
        for f in factions
    ]


def region_problems(state: GameState, plan: RegionPlan, entrance_id: str | None) -> list[str]:
    """Content checks for the repair prompt (names resolve, no banned or duplicate names)."""
    names = [lp.name for lp in plan.locations]
    known = {normalize(n) for n in names}
    problems = name_problems("location", names, [], state.language)
    for lp in plan.locations:
        for ep in lp.exits:
            if normalize(ep.to) not in known or normalize(ep.to) == normalize(lp.name):
                problems.append(f"exit from {lp.name!r} to {ep.to!r}: not another planned location")
    # a known region is joined, not repeated (legacy `connectExistingRegion`)
    problems += name_problems("location", [rp.name for rp in plan.region_exits], [], state.language)
    itself = [s.name for s in state.region_stubs.values() if s.entrance_stub_id == entrance_id]
    problems += [
        f"region exit {rp.name!r}: that is this region"
        for rp in plan.region_exits
        if normalize(rp.name) in {normalize(n) for n in itself}
    ]
    for rp in plan.region_exits:
        if normalize(rp.from_location) not in known:
            problems.append(f"region exit {rp.name!r}: unknown from_location {rp.from_location!r}")
    return problems + _vehicle_problems(state, plan) + _weather_problems(state, plan)


def _vehicle_problems(state: GameState, plan: RegionPlan) -> list[str]:
    """B8-08: vehicle names are new, every stop is a planned place, the entrance of a planned
    region exit or a place in a known region."""
    vehicles = [v for lp in plan.locations for v in lp.vehicles]
    problems = name_problems(
        "location", [v.name for v in vehicles], [lp.name for lp in plan.locations], state.language
    )
    for v in vehicles:
        problems += [
            f"vehicle {v.name!r}: no location {stop.location!r} in {stop.region or 'this region'!r}"
            ", use a planned location, one of your region exits or a known region"
            for stop in v.destinations
            if _stop(state, plan, stop) is None
        ]
    return problems


def _stop(state: GameState, plan: RegionPlan, stop: VehicleStop) -> tuple[str, str] | None:
    """("place", name) in the plan, ("pending", region exit name) of the plan, ("known",
    location id) elsewhere, or None (legacy `resolveDestinationLocationId`)."""
    if stop.region is None:
        planned = {normalize(lp.name) for lp in plan.locations}
        return ("place", normalize(stop.location)) if normalize(stop.location) in planned else None
    if normalize(stop.region) in {normalize(rp.name) for rp in plan.region_exits}:
        return "pending", normalize(stop.region)
    for pending in state.region_stubs.values():
        if normalize(pending.name) == normalize(stop.region) and pending.entrance_stub_id:
            return "known", pending.entrance_stub_id
    for region in state.regions.values():
        if normalize(region.name) != normalize(stop.region):
            continue
        inside = [loc for loc in state.locations.values() if loc.region_id == region.id]
        named = [loc for loc in inside if normalize(loc.name) == normalize(stop.location)]
        found = named[0].id if named else region.entrance_location_id
        return ("known", found) if found else None
    return None


def _weather_problems(state: GameState, plan: RegionPlan) -> list[str]:
    if plan.weather is None:
        return []
    seasons = [s.name for s in state.calendar.seasons]
    problems = []
    if plan.weather.dynamic and not plan.weather.seasons:
        problems.append("weather: dynamic weather needs at least one season")
    for sw in plan.weather.seasons:
        if normalize(sw.season) not in {normalize(n) for n in seasons}:
            problems.append(f"weather: unknown season {sw.season!r}, use one of {seasons}")
        for wt in sw.weather_types:
            if wt.min_minutes > wt.max_minutes:
                problems.append(f"weather {wt.name!r}: min_minutes is above max_minutes")
    return problems


def _weather(plan: RegionPlan) -> Weather:
    if plan.weather is None:
        return Weather(dynamic=False)
    return Weather(
        dynamic=plan.weather.dynamic,
        seasons=[
            SeasonWeather(
                season=sw.season,
                weather_types=[WeatherType(**wt.model_dump()) for wt in sw.weather_types],
            )
            for sw in plan.weather.seasons
        ],
    )


def region_commands(
    state: GameState,
    plan: RegionPlan,
    *,
    region_id: str,
    name: str,
    parent_id: str | None,
    faction_id: str | None,
    level: int,
    entrance: Location | None,
    rules: CampaignRules,
) -> list[Command]:
    """A generated region: its locations as stubs (the first one is the entrance, an existing
    stub when given), two-way exits between them and pending neighbour regions."""
    ids, exit_ids = _Ids(state.locations), _Ids(state.exits)
    stub_ids = _Ids(state.regions, state.region_stubs)
    by_name: dict[str, Location] = {}
    pending: dict[str, str] = {}  # planned region exit -> its entrance stub
    commands: list[Command] = []
    for i, lp in enumerate(plan.locations):
        info = StubInfo(
            short_description=lp.short_description,
            relative_level=lp.relative_level,
            weather=lp.weather,
            npcs=lp.npcs,
            hostiles=lp.hostiles,
        )
        fields = {
            "name": lp.name,
            "region_id": region_id,
            "short_description": lp.short_description,
            "base_level": _level(level, lp.relative_level, rules),
        }
        if i == 0 and entrance is not None:
            origin = entrance.stub.origin_location_id if entrance.stub else None
            loc = entrance.model_copy(
                update=fields | {"stub": info.model_copy(update={"origin_location_id": origin})}
            )
            commands.append(UpdateLocation(location=loc))
        else:
            loc = Location(id=ids(lp.name, "location"), is_stub=True, stub=info, **fields)
            commands.append(AddLocation(location=loc))
        by_name[normalize(lp.name)] = loc
    pairs = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    for lp in plan.locations:
        for ep in lp.exits:
            a, b = by_name[normalize(lp.name)], by_name[normalize(ep.to)]
            for x, y in ((a, b), (b, a)):
                if (x.id, y.id) not in pairs:
                    pairs.add((x.id, y.id))
                    commands.append(AddExit(exit=_exit(exit_ids, x, y, ep.travel_minutes)))
    for rp in plan.region_exits:
        origin_loc = by_name[normalize(rp.from_location)]
        known = _known_region_place(state, rp.name, region_id, entrance)
        if known is not None:
            there = state.locations[known]
            for x, y in ((origin_loc, there), (there, origin_loc)):
                if (x.id, y.id) not in pairs:
                    pairs.add((x.id, y.id))
                    commands.append(AddExit(exit=_exit(exit_ids, x, y, rp.travel_minutes)))
            pending[normalize(rp.name)] = known
            continue
        entry = _region_entry(
            state,
            ids,
            stub_ids,
            origin_loc,
            name=rp.name,
            description=rp.description,
            relation=rp.relation,
            relative_level=rp.relative_level,
            minutes=rp.travel_minutes,
            rules=rules,
        )
        target = next(c.location for c in entry if isinstance(c, AddLocation))
        commands += [*entry, AddExit(exit=_exit(exit_ids, origin_loc, target, rp.travel_minutes))]
        pending[normalize(rp.name)] = target.id
    for lp in plan.locations:
        for vp in lp.vehicles:
            commands += _vehicle_commands(
                state,
                plan,
                vp,
                by_name[normalize(lp.name)],
                by_name,
                pending,
                ids,
                stub_ids,
                exit_ids,
                rules,
            )
    region = Region(
        id=region_id,
        name=name,
        description=plan.description,
        short_description=plan.short_description,
        parent_region_id=parent_id,
        controlling_faction_id=faction_id,
        average_level=level,
        entrance_location_id=by_name[normalize(plan.locations[0].name)].id,
        weather=_weather(plan),
        random_events=list(plan.random_events),
        important_npcs=plan.important_npcs,
    )
    return [AddRegion(region=region), *commands]


def _vehicle_commands(
    state: GameState,
    plan: RegionPlan,
    vp: VehiclePlan,
    dock: Location,
    by_name: dict[str, Location],
    pending: dict[str, str],
    ids: _Ids,
    stub_ids: _Ids,
    exit_ids: _Ids,
    rules: CampaignRules,
) -> list[Command]:
    """B8-08 (legacy `generateRegionExitStubs`, vehicle groups): docked like an arrived
    vehicle (`vehicles.arrive_due`). "large": a stub location; "huge": a pending region within
    this one whose entrance stub carries the `VehicleInfo`. A fixed route starts at the dock."""
    stops = []
    for stop in vp.destinations:
        found = _stop(state, plan, stop)
        if found is None:  # refused by `_vehicle_problems`
            continue
        kind, key = found
        if kind == "place":
            key = by_name[key].id
        elif kind == "pending":
            key = pending[key]
        stops.append(key)  # "known": already a location id
    route = list(dict.fromkeys([dock.id, *stops] if stops else []))
    commands: list[Command] = []
    if vp.size == "large":
        boat = Location(
            id=ids(vp.name, "location"),
            name=vp.name,
            short_description=vp.short_description,
            region_id=dock.region_id,
            base_level=dock.base_level,
            is_stub=True,
            stub=StubInfo(
                purpose=f"Interior of the vehicle {vp.name!r}.",
                short_description=vp.short_description,
                blueprint_description=vp.description,
                origin_location_id=dock.id,
            ),
        )
    else:
        entry = _region_entry(
            state,
            ids,
            stub_ids,
            dock,
            name=vp.name,
            description=vp.description,
            relation=RegionRelation.WITHIN,
            relative_level=0,
            minutes=DOCK_MINUTES,
            rules=rules,
        )
        commands += [c for c in entry if not isinstance(c, AddLocation)]
        boat = next(c.location for c in entry if isinstance(c, AddLocation))
    board = _exit(exit_ids, dock, boat, DOCK_MINUTES).model_copy(update={"is_vehicle": True})
    leave = _exit(exit_ids, boat, dock, DOCK_MINUTES)
    docked = VehicleInfo(
        destination_ids=route,
        current_destination_id=dock.id,
        exit_id=leave.id,
        icon=vp.icon,
        whole_region=vp.size == "huge",
    )
    return [
        *commands,
        AddLocation(location=boat.model_copy(update={"vehicle": docked})),
        AddExit(exit=leave),
        AddExit(exit=board),
    ]


def location_problems(
    state: GameState, details: LocationDetails, region_id: str, location_id: str | None = None
) -> list[str]:
    actors = [a.name for a in state.actors.values()]
    problems = name_problems("npc", [n.name for n in details.npcs], actors, state.language)
    items = name_problems("item", [t.name for t in details.things], [], state.language)
    problems += [p for p in items if "already used" not in p]  # two chairs are fine
    places = [loc.name for loc in state.locations.values() if loc.region_id == region_id]
    places += [s.name for s in state.region_stubs.values()]
    problems += name_problems(
        "location", [e.name for e in details.new_exits], places, state.language
    )
    for npc in details.npcs:  # routine places are not checked: unknown ones are dropped
        try:
            _faction(state, npc.faction)
        except RuleViolation as exc:
            problems.append(f"npc {npc.name!r}: {exc}")
        if unknown := set(npc.attributes) - set(default_attributes()):
            problems.append(f"npc {npc.name!r}: unknown attributes {sorted(unknown)}")
    return problems + thing_problems([*details.things, *(t for n in details.npcs for t in n.items)])


def thing_problems(things: Sequence[ThingPlan]) -> list[str]:
    """What `_thing` would refuse, for the repair prompt instead of a failed apply (S51 smoke)."""
    problems = []
    for t in things:
        if t.gear_slot and slugify(t.gear_slot) not in _slot_types():
            problems.append(f"thing {t.name!r}: gear_slot must be one of {sorted(_slot_types())}")
        if unknown := set(t.attribute_bonuses) - set(default_attributes()):
            problems.append(
                f"thing {t.name!r}: unknown attributes {sorted(unknown)}; "
                f"use {sorted(default_attributes())}"
            )
    return problems


def appear_problems(state: GameState, changes: Sequence[Change]) -> list[str]:
    """FP-089 for characters the story introduces: banned or taken names go back to the model
    (legacy `ensureNpcByName` -> `enforceBannedNpcNameForPlayer`, `server.js:7313`)."""
    names = [c.name for c in changes if isinstance(c, NpcAppear)]
    return name_problems("npc", names, [a.name for a in state.actors.values()], state.language)


def important_left(state: GameState, region_id: str) -> int:
    """Legacy `numImportantNPCs`: the region's quota minus the important characters in it.
    ponytail: counted where they are now, so one who wandered off frees a place; a home region
    per character if that ever matters."""
    region = state.regions.get(region_id)
    there = sum(
        1
        for a in state.actors.values()
        if a.important
        and a.location_id in state.locations
        and state.locations[a.location_id].region_id == region_id
    )
    return max(0, (region.important_npcs if region else 0) - there)


def location_commands(
    state: GameState, location_id: str, details: LocationDetails, rules: CampaignRules
) -> list[Command]:
    """Expands a stub in place (same id): description, NPCs, things, onward exits and the
    reverse edges that wait for the expansion (FP-062). Uses and advances `state.rng`."""
    loc = state.locations[location_id]
    if not loc.is_stub:
        raise _reject("already_expanded", f"{location_id!r} is not a stub")
    hostiles = sum(n.is_hostile for n in details.npcs)
    expanded = loc.model_copy(
        update={
            "description": details.description,
            "short_description": details.short_description,
            "danger_level": details.danger_level,
            "is_stub": False,
            "stub": None,
            "has_generated_stubs": bool(details.new_exits),
            "random_events": list(details.random_events),
            "generation_hints": GenerationHints(
                weather=details.weather,
                npcs=len(details.npcs) - hostiles,
                hostiles=hostiles,
                items=sum(t.kind is ThingKind.ITEM for t in details.things),
                scenery=sum(t.kind is ThingKind.SCENERY for t in details.things),
            ),
        }
    )
    commands: list[Command] = [UpdateLocation(location=expanded)]
    actor_ids, thing_ids = _Ids(state.actors), _Ids(state.things)
    ids, exit_ids = _Ids(state.locations), _Ids(state.exits)
    stub_ids = _Ids(state.regions, state.region_stubs)
    here = Holder(kind="location", id=location_id)
    left = important_left(state, loc.region_id)
    for plan in details.npcs:
        level = _level(loc.base_level, plan.relative_level, rules)
        npc = _new_npc(state, plan, actor_ids(plan.name, "npc"), level, location_id, rules)
        if npc.important and left <= 0:  # beyond the quota: an ordinary character
            npc.important = False
            log.info("important_npc_over_quota", extra={"region_id": loc.region_id})
        left -= npc.important
        commands.append(AddActor(actor=npc))
        commands += _carried(state, npc.id, plan.items, thing_ids, level)
    for item in details.things:
        level = _level(loc.base_level, item.relative_level, rules)
        thing = _thing(item, thing_ids(item.name, "thing"), level, state.rng)
        commands.append(AddThing(thing=thing, holder=here))
    pairs = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    for e in state.exits.values():
        source = state.locations[e.from_location_id]
        reverse = (location_id, source.id)
        if e.to_location_id == location_id and e.bidirectional and reverse not in pairs:
            pairs.add(reverse)
            commands.append(AddExit(exit=_exit(exit_ids, expanded, source, e.travel_minutes)))
    for new in details.new_exits:
        if new.kind == "location":
            target = Location(
                id=ids(new.name, "location"),
                name=new.name,
                short_description=new.description,
                region_id=loc.region_id,
                base_level=loc.base_level,
                is_stub=True,
                stub=StubInfo(origin_location_id=location_id, short_description=new.description),
            )
            commands.append(AddLocation(location=target))
        else:
            entry = _region_entry(
                state,
                ids,
                stub_ids,
                expanded,
                name=new.name,
                description=new.description,
                relation=RegionRelation.ADJACENT,
                relative_level=1,
                minutes=new.travel_minutes,
                rules=rules,
            )
            commands += entry
            target = next(c.location for c in entry if isinstance(c, AddLocation))
        commands.append(AddExit(exit=_exit(exit_ids, expanded, target, new.travel_minutes)))
    return commands


def new_place_commands(
    state: GameState,
    origin_id: str,
    *,
    name: str,
    description: str,
    kind: Literal["location", "region"],
    minutes: int,
    rules: CampaignRules,
) -> tuple[list[Command], Location]:
    """FP-063, legacy `POST /api/locations/:id/exits` with a new destination: a stub in the
    origin's region, or the entrance stub of a new region *within* it (an inn in the village);
    either is generated when first entered (FP-062). Returns the commands and the new stub."""
    origin = state.locations[origin_id]
    ids = _Ids(state.locations)
    if kind == "location":
        target = Location(
            id=ids(name, "location"),
            name=name,
            short_description=description,
            region_id=origin.region_id,
            base_level=origin.base_level,
            is_stub=True,
            stub=StubInfo(origin_location_id=origin_id, short_description=description),
        )
        return [AddLocation(location=target)], target
    entry = _region_entry(
        state,
        ids,
        _Ids(state.regions, state.region_stubs),
        origin,
        name=name,
        description=description,
        relation=RegionRelation.WITHIN,
        relative_level=0,
        minutes=minutes,
        rules=rules,
    )
    return entry, next(c.location for c in entry if isinstance(c, AddLocation))


def arrival_commands(
    state: GameState, location_id: str, plans: Sequence[NpcPlan], rules: CampaignRules
) -> list[Command]:
    """FP-073: the hostiles of an arrival, hostile whatever the answer says; the faction of
    a faction arrival is set by the caller in the plans."""
    loc = state.locations[location_id]
    actor_ids, thing_ids = _Ids(state.actors), _Ids(state.things)
    commands: list[Command] = []
    for plan in plans:
        level = _level(loc.base_level, plan.relative_level, rules)
        npc = _new_npc(state, plan, actor_ids(plan.name, "npc"), level, location_id, rules)
        npc.is_hostile, npc.important, npc.routine = True, False, None
        commands.append(AddActor(actor=npc))
        commands += _carried(state, npc.id, plan.items, thing_ids, level)
    return commands


def _carried(
    state: GameState, actor_id: str, plans: Sequence[ThingPlan], ids: "_Ids", level: int
) -> list[Command]:
    """An actor's items; equippable ones are worn in the first free slot (FP-043)."""
    commands: list[Command] = []
    holder = Holder(kind="actor", id=actor_id)
    worn: set[str] = set()
    slots = default_gear_slots()
    for plan in plans:
        thing = _thing(plan, ids(plan.name, "thing"), level, state.rng)
        commands.append(AddThing(thing=thing, holder=holder))
        free = [s.id for s in slots.values() if s.type == thing.gear_slot and s.id not in worn]
        if free:
            worn.add(free[0])
            commands.append(Equip(actor_id=actor_id, item_id=thing.id, slot=free[0]))
    return commands


def detail_commands(
    state: GameState, details: NpcDetails, asked: Collection[str], rules: CampaignRules
) -> list[Command]:
    """B8-09: sketched NPCs get what a generated one has; ratings become values as in
    `_new_npc` (campaign RNG), unknown attributes and NPCs that were not asked are ignored."""
    commands: list[Command] = []
    for detail in details.npcs:
        npc = state.actors.get(detail.actor_id)
        if npc is None or npc.id not in asked or not npc.sketch:
            continue
        filled = npc.model_copy(deep=True)
        for attribute, rating in detail.attributes.items():
            if attribute in filled.attributes:
                filled.attributes[attribute] = rating_value(rating, state.rng)
        filled.class_name, filled.race = detail.class_name, detail.race
        filled.gender, filled.currency = detail.gender, detail.currency
        filled.personality.goals = list(detail.goals)
        _give_powers(filled, detail.abilities, detail.spells, rules)
        filled.sketch = False
        old_max = max_health(npc, rules.character)
        filled.health = npc.health / old_max * max_health(filled, rules.character)
        commands.append(UpdateActor(actor=filled))
        holder = Holder(kind="actor", id=npc.id)
        commands += thing_commands(state, detail.items, holder, npc.level)
    return commands


def thing_commands(
    state: GameState, plans: Sequence[ThingPlan], holder: Holder, level: int
) -> list[Command]:
    ids = _Ids(state.things)
    return [
        AddThing(thing=_thing(p, ids(p.name, "thing"), level, state.rng), holder=holder)
        for p in plans
    ]


def apply_all(state: GameState, commands: Sequence[Command], rules: CampaignRules) -> GameState:
    """All or nothing on a copy; raises `RuleViolation` and leaves `state` untouched."""
    candidate = state.model_copy(deep=True)
    for command in commands:
        apply(candidate, command, rules)
    if problems := invariant_violations(candidate):
        raise _reject("invariant_violation", "; ".join(problems[:5]))
    return candidate


def history_command(
    state: GameState,
    *,
    role: Role,
    kind: str,
    content: str = "",
    created_at: datetime,
    location_id: str | None = None,
) -> AddHistory:
    """A history entry; narration text from the model enters the state only through here."""
    taken = {h.id for h in state.history}
    entry = HistoryEntry(
        id=new_id(f"h-{len(state.history) + 1}", taken, "h"),
        role=role,
        kind=kind,
        content=content,
        location_id=location_id or state.actors[state.player_id].location_id,
        time=state.time,
        created_at=created_at,
    )
    return AddHistory(entry=entry)
