"""The only path from AI output to the game state (backend/AGENTS.md §11, architecture §7.4).

Each `ProposedChange` is checked (references, rule bounds from `CampaignRules`), translated
into domain commands and applied to a copy of the state. A proposal that fails anywhere is
rejected with its reason and leaves no trace; the others are kept. The caller commits the
resulting state once per turn (TI-03).
"""

import logging
import math
from collections.abc import Iterable, Sequence
from datetime import datetime

from pydantic import BaseModel, ValidationError

from app.ai.schemas.changes import (
    AnyChange,
    Condition,
    Consume,
    Currency,
    Damage,
    DefeatedEnemy,
    Drop,
    Experience,
    Heal,
    ItemAppear,
    ItemUsed,
    NeedChange,
    NewExit,
    NewSkill,
    NpcAppear,
    NpcArrival,
    NpcDeparture,
    ObjectiveCompleted,
    PickUp,
    QuestReceived,
    StatusGained,
    StatusLost,
    TimePassed,
    Transfer,
)
from app.ai.schemas.generation import (
    LocationDetails,
    NpcPlan,
    RegionPlan,
    ThingPlan,
)
from app.domain.characters.actor import Actor, max_health, new_actor
from app.domain.characters.attributes import Rating, default_attributes, rating_value
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.needs import default_need_bars, init_need_bars
from app.domain.characters.skills import SkillDefinition, SkillRegistry
from app.domain.characters.status_effects import StatusEffect
from app.domain.commands import (
    AddActor,
    AddExit,
    AddHistory,
    AddLocation,
    AddQuest,
    AddRegion,
    AddRegionStub,
    AddSkill,
    AddStatusEffect,
    AddThing,
    AdvanceTime,
    AwardXp,
    ChangeCurrency,
    ChangeHealth,
    ChangeNeed,
    Command,
    CompleteObjective,
    Equip,
    Holder,
    MoveActor,
    MoveThing,
    RemoveStatusEffect,
    RemoveThing,
    SetCondition,
    UpdateLocation,
    actor,
    apply,
    held,
)
from app.domain.errors import RuleViolation
from app.domain.ids import new_id, slugify
from app.domain.items.rarity import roll_rarity
from app.domain.items.thing import Thing, ThingKind
from app.domain.naming import name_problems, normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.rules.progression import defeat_xp
from app.domain.state import GameState, invariant_violations
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.quests import Objective, Quest
from app.domain.world.exits import Exit
from app.domain.world.location import GenerationHints, Location, StubInfo
from app.domain.world.region import Region, RegionRelation, RegionStub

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


def _here(state: GameState) -> str:
    location_id = state.actors[state.player_id].location_id
    if location_id is None:
        raise _reject("no_location", "the player is nowhere")
    return location_id


def _present(state: GameState, actor_id: str) -> Actor:
    a = actor(state, actor_id)
    if a.location_id != _here(state):
        raise _reject("not_present", f"{actor_id!r} is not at the current location")
    return a


def _npc(state: GameState, actor_id: str) -> Actor:
    a = actor(state, actor_id)
    if not a.is_npc:
        raise _reject("not_an_npc", f"{actor_id!r} is the player")
    return a


def _holder_of(state: GameState, thing_id: str) -> Holder:
    for a in state.actors.values():
        if thing_id in a.inventory:
            return Holder(kind="actor", id=a.id)
    for loc in state.locations.values():
        if thing_id in loc.things:
            return Holder(kind="location", id=loc.id)
    for t in state.things.values():
        if thing_id in t.contents:
            return Holder(kind="container", id=t.id)
    raise _reject("unknown_reference", f"unknown thing {thing_id!r}")


def _move(state: GameState, thing_id: str, count: int, source: Holder, target: Holder) -> Command:
    available = held(state, source).get(thing_id)
    if available is None:
        raise _reject("unknown_reference", f"{thing_id!r} is not held by {source.id!r}")
    partial = count < available
    split = new_id(state.things[thing_id].name, state.things, "thing") if partial else None
    return MoveThing(thing_id=thing_id, count=count, source=source, target=target, new_id=split)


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


def to_commands(state: GameState, change: Change, rules: CampaignRules) -> list[Command]:
    """Checks references and bounds; raises `RuleViolation` with a stable code."""
    player = state.player_id
    match change:
        case ItemAppear():
            _bounded(change.quantity, rules.max_item_quantity, "quantity")
            if change.actor_id is not None:
                _present(state, change.actor_id)
                if change.kind is ThingKind.SCENERY:
                    raise _reject("invalid_holder", "scenery cannot be carried")
                holder = Holder(kind="actor", id=change.actor_id)
            else:
                holder = Holder(kind="location", id=_here(state))
            thing = Thing(
                id=new_id(change.name, state.things, "thing"),
                name=change.name,
                description=change.description,
                kind=change.kind,
            )
            return [AddThing(thing=thing, count=change.quantity, holder=holder)]
        case PickUp():
            _present(state, change.actor_id)
            source = Holder(kind="location", id=_here(state))
            target = Holder(kind="actor", id=change.actor_id)
            return [_move(state, change.thing_id, change.quantity, source, target)]
        case Drop():
            _present(state, change.actor_id)
            source = Holder(kind="actor", id=change.actor_id)
            target = Holder(kind="location", id=_here(state))
            return [_move(state, change.thing_id, change.quantity, source, target)]
        case Transfer():
            _present(state, change.from_actor_id)
            _present(state, change.to_actor_id)
            source = Holder(kind="actor", id=change.from_actor_id)
            target = Holder(kind="actor", id=change.to_actor_id)
            return [_move(state, change.thing_id, change.quantity, source, target)]
        case Consume():
            holder = _holder_of(state, change.thing_id)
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
            user = _present(state, change.target_actor_id)
            if user.is_dead:
                raise _reject("actor_dead", f"{user.id!r} is dead")
            holder = _holder_of(state, change.thing_id)
            if holder.kind == "actor":
                _present(state, holder.id)
            elif holder.kind == "location" and holder.id != _here(state):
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
                enemy.location_id not in (_here(state), None)
                or enemy.id in state.actors[player].party_member_ids
            ):
                raise _reject("invalid_action", f"{enemy.id!r} is no enemy here")
            return [AwardXp(actor_id=player, amount=defeat_xp(enemy.level), capped=False)]
        case Condition():
            subject = actor(state, change.actor_id)
            if change.outcome == "dead" and not subject.is_npc:
                # ponytail: the player's death needs a game-over flow; it comes with combat (B6)
                raise _reject("player_death", "the player cannot die through a story change")
            return [SetCondition(actor_id=subject.id, outcome=change.outcome)]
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
            here = _here(state)
            npc = new_actor(
                rules.character,
                SkillRegistry(skills=state.skills),
                id=new_id(change.name, state.actors, "npc"),
                name=change.name,
                is_npc=True,
                level=min(state.locations[here].base_level, rules.character.max_level),
            )
            npc.description, npc.short_description = change.description, change.short_description
            npc.is_hostile, npc.location_id = change.is_hostile, here
            init_need_bars(npc, default_need_bars())
            return [AddActor(actor=npc)]
        case NpcArrival():
            npc = _npc(state, change.actor_id)
            if npc.is_dead or npc.location_id == _here(state):
                raise _reject("invalid_action", f"{npc.id!r} cannot arrive here")
            return [MoveActor(actor_id=npc.id, location_id=_here(state))]
        case NpcDeparture():
            npc = _present(state, change.actor_id)
            _npc(state, npc.id)
            if change.location_id == _here(state):
                raise _reject("invalid_action", "a departure needs another destination")
            if change.location_id is not None and change.location_id not in state.locations:
                raise _reject("unknown_reference", f"unknown location {change.location_id!r}")
            return [MoveActor(actor_id=npc.id, location_id=change.location_id)]
        case NewExit():
            return _new_exit(state, change, rules)
        case TimePassed():
            _bounded(change.minutes, rules.max_minutes_per_turn, "minutes")
            return [AdvanceTime(minutes=change.minutes)]
        case QuestReceived():
            if change.giver_id is not None:
                actor(state, change.giver_id)
            quest = Quest(
                id=new_id(change.name, state.quests, "quest"),
                name=change.name,
                description=change.description,
                giver_id=change.giver_id,
                objectives=[
                    Objective(id=f"o{i}", description=text)
                    for i, text in enumerate(change.objectives, 1)
                ],
            )
            return [AddQuest(quest=quest)]
        case ObjectiveCompleted():
            return [CompleteObjective(quest_id=change.quest_id, objective_id=change.objective_id)]
    raise AssertionError(f"unhandled change {change!r}")  # pragma: no cover


def exit_between(state: GameState, origin: str, target: str, name: str, minutes: int) -> Exit:
    return Exit(
        id=new_id(f"{origin}-to-{target}", state.exits, "exit"),
        from_location_id=origin,
        to_location_id=target,
        name=name,
        travel_minutes=minutes,
    )


def _new_exit(state: GameState, change: NewExit, rules: CampaignRules) -> list[Command]:
    _bounded(change.travel_minutes, rules.max_travel_minutes, "travel minutes")
    here = _here(state)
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


def apply_changes(state: GameState, changes: Sequence[Change], rules: CampaignRules) -> ApplyResult:
    """Applies what is valid, one proposal at a time on a copy; never mutates `state`."""
    result = ApplyResult(state=state)
    created = 0
    defeated: set[str] = set()
    any_defeat = any(isinstance(c, DefeatedEnemy) for c in changes)
    for change in changes:
        try:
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
            commands = to_commands(candidate, change, rules)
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
    return Thing(
        id=id,
        name=plan.name,
        kind=plan.kind,
        description=plan.description,
        short_description=plan.short_description,
        item_type=plan.item_type,
        gear_slot=slot if plan.kind is ThingKind.ITEM else None,
        value=plan.value,
        weight=plan.weight,
        level=level,
        relative_level=plan.relative_level,
        rarity=roll_rarity(rng).label if plan.kind is ThingKind.ITEM else None,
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
    npc.class_name, npc.race, npc.gender = plan.class_name, plan.race, plan.gender
    npc.faction_id, npc.is_hostile = _faction(state, plan.faction), plan.is_hostile
    npc.currency, npc.location_id = plan.currency, location_id
    npc.personality.goals = list(plan.goals)
    init_need_bars(npc, default_need_bars())
    return npc


def _exit(ids: _Ids, origin: Location, target: Location, minutes: int) -> Exit:
    return Exit(
        id=ids(f"{origin.id}-to-{target.id}", "exit"),
        from_location_id=origin.id,
        to_location_id=target.id,
        name=target.name,
        travel_minutes=minutes,
    )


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


def region_problems(state: GameState, plan: RegionPlan, entrance_id: str | None) -> list[str]:
    """Content checks for the repair prompt (names resolve, no banned or duplicate names)."""
    names = [lp.name for lp in plan.locations]
    known = {normalize(n) for n in names}
    problems = name_problems("location", names, [], state.language)
    for lp in plan.locations:
        for ep in lp.exits:
            if normalize(ep.to) not in known or normalize(ep.to) == normalize(lp.name):
                problems.append(f"exit from {lp.name!r} to {ep.to!r}: not another planned location")
    taken = [r.name for r in state.regions.values()] + [
        s.name for s in state.region_stubs.values() if s.entrance_stub_id != entrance_id
    ]
    problems += name_problems(
        "location", [rp.name for rp in plan.region_exits], taken, state.language
    )
    for rp in plan.region_exits:
        if normalize(rp.from_location) not in known:
            problems.append(f"region exit {rp.name!r}: unknown from_location {rp.from_location!r}")
    return problems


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
    region = Region(
        id=region_id,
        name=name,
        description=plan.description,
        short_description=plan.short_description,
        parent_region_id=parent_id,
        controlling_faction_id=faction_id,
        average_level=level,
        entrance_location_id=by_name[normalize(plan.locations[0].name)].id,
    )
    return [AddRegion(region=region), *commands]


def location_problems(state: GameState, details: LocationDetails, region_id: str) -> list[str]:
    actors = [a.name for a in state.actors.values()]
    problems = name_problems("npc", [n.name for n in details.npcs], actors, state.language)
    items = name_problems("item", [t.name for t in details.things], [], state.language)
    problems += [p for p in items if "already used" not in p]  # two chairs are fine
    places = [loc.name for loc in state.locations.values() if loc.region_id == region_id]
    places += [s.name for s in state.region_stubs.values()]
    problems += name_problems(
        "location", [e.name for e in details.new_exits], places, state.language
    )
    for npc in details.npcs:
        try:
            _faction(state, npc.faction)
        except RuleViolation as exc:
            problems.append(f"npc {npc.name!r}: {exc}")
        if unknown := set(npc.attributes) - set(default_attributes()):
            problems.append(f"npc {npc.name!r}: unknown attributes {sorted(unknown)}")
    for t in details.things:
        if t.gear_slot and slugify(t.gear_slot) not in _slot_types():
            problems.append(f"thing {t.name!r}: gear_slot must be one of {sorted(_slot_types())}")
    return problems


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
    for plan in details.npcs:
        level = _level(loc.base_level, plan.relative_level, rules)
        npc = _new_npc(state, plan, actor_ids(plan.name, "npc"), level, location_id, rules)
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
