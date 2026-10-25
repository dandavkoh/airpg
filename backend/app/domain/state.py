"""The `GameState` aggregate: everything a campaign persists (architecture §8, ADR-06).

Invariants are checked whenever a state is built or loaded (`model_validate*`) and can be
re-checked after in-place changes with `invariant_violations`. A state that breaks one is
never accepted: loading it fails (`campaign_corrupt`), a command producing it is rejected.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.domain.characters.actor import Actor
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.skills import SkillDefinition
from app.domain.encounter import Combat
from app.domain.fields import Language, LongText
from app.domain.ids import Id
from app.domain.items.barter import BarterSession
from app.domain.items.thing import Thing
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.story.factions import Faction
from app.domain.story.history import HistoryEntry, SceneSummary
from app.domain.story.lorebooks import Lorebook
from app.domain.story.mysteries import MysteryBox, MysteryThread
from app.domain.story.plot import PlotNotes
from app.domain.story.quests import Quest
from app.domain.story.trackers import Tracker
from app.domain.world.calendar import Calendar
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.profile import WorldProfile
from app.domain.world.region import Region, RegionStub
from app.domain.world.scheduled_events import ScheduledEvent
from app.domain.world.time import GameTime

SCHEMA_VERSION = 3


class GameState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = SCHEMA_VERSION
    language: Language  # narration language of this campaign (BCP-47)
    world: WorldProfile
    calendar: Calendar
    time: GameTime = GameTime()
    in_combat: bool = False  # FP-097: legacy `Globals.inCombat`
    combat: Combat | None = None  # initiative order and round once rolled (rules §14.1)
    rng: Rng
    player_id: Id
    actors: dict[Id, Actor]
    things: dict[Id, Thing] = {}
    locations: dict[Id, Location]
    regions: dict[Id, Region]
    region_stubs: dict[Id, RegionStub] = {}
    exits: dict[Id, Exit] = {}
    factions: dict[Id, Faction] = {}
    skills: dict[Id, SkillDefinition] = {}
    quests: dict[Id, Quest] = {}  # the player's quest journal
    quest_offers: dict[Id, Quest] = {}  # FP-090: offered, waiting for the player's answer
    trackers: dict[Id, Tracker] = {}
    scheduled_events: dict[Id, ScheduledEvent] = {}
    barter_sessions: dict[Id, BarterSession] = {}  # FP-084, persisted (BUG-12)
    mystery_boxes: dict[Id, MysteryBox] = {}
    mystery_threads: dict[Id, MysteryThread] = {}
    history: list[HistoryEntry] = []
    scenes: list[SceneSummary] = []
    player_guidance: LongText = ""  # FP-025: the player's notes for the narrator
    offscreen_checked: GameTime | None = None  # NF-14: last offscreen checkpoint handled
    rules: CampaignRules | None = None  # FP-105: this campaign's rules; None = app defaults
    lorebooks: dict[Id, Lorebook] = {}  # FP-075
    plot: PlotNotes = PlotNotes()  # FP-024
    mysteries_checked: int = 0  # FP-093: turn of the last mystery cleanup

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> Self:
        """Copies share the (frozen, append-only) history entries: a turn copies the state
        several times, and a long story would dominate every copy (B8 performance)."""
        memo = {} if memo is None else memo
        memo.update((id(entry), entry) for entry in self.history)
        return super().__deepcopy__(memo)

    @model_validator(mode="after")
    def _invariants(self) -> Self:
        problems = invariant_violations(self)
        if problems:
            shown = "; ".join(problems[:20])
            more = f" (+{len(problems) - 20} more)" if len(problems) > 20 else ""
            raise ValueError(f"{len(problems)} invariant violation(s): {shown}{more}")
        return self


class _Problems(list[str]):
    def missing(
        self, owner: str, what: str, ids: Iterable[str | None], known: Mapping[str, object]
    ) -> None:
        self.extend(
            f"{owner}: unknown {what} {r!r}" for r in ids if r is not None and r not in known
        )


def actors_named(state: GameState, name: str, location_id: str | None) -> list[Actor]:
    """FP-054: characters at a location whose name or alias matches (case, spacing and
    punctuation ignored). More than one means the name is ambiguous there."""
    key = normalize(name)
    return [
        a
        for a in state.actors.values()
        if a.location_id == location_id and key in {normalize(n) for n in [a.name, *a.aliases]}
    ]


def invariant_violations(state: GameState) -> list[str]:
    """Every broken rule, as readable messages; empty when the state is consistent."""
    problems = _Problems()
    for name in type(state).model_fields:
        collection = getattr(state, name)
        if isinstance(collection, dict):
            problems += [
                f"{name}[{k!r}] has id {v.id!r}" for k, v in collection.items() if k != v.id
            ]
    _actors(state, problems)
    _combat(state, problems)
    _things(state, problems)
    _world(state, problems)
    _story(state, problems)
    return list(problems)


def _actors(state: GameState, problems: _Problems) -> None:
    player = state.actors.get(state.player_id)
    if player is None or player.is_npc:
        problems.append(f"player {state.player_id!r} is not a player actor")
    slots = default_gear_slots()
    for a in state.actors.values():
        owner = f"actor {a.id}"
        problems.missing(
            owner, "location", [a.location_id, a.previous_location_id], state.locations
        )
        problems.missing(
            owner, "location", [a.last_seen.location_id] if a.last_seen else [], state.locations
        )
        problems.missing(owner, "party member", a.party_member_ids, state.actors)
        problems.missing(owner, "faction", [a.faction_id, *a.faction_standings], state.factions)
        problems.missing(owner, "actor", [*a.dispositions, *a.relationships], state.actors)
        problems.missing(owner, "skill", a.skills, state.skills)
        if a.routine:
            places = [*a.routine.schedule.values()]
            places += [p for s in a.routine.seasons.values() for p in s.values()]
            problems.missing(owner, "routine location", places, state.locations)
        if a.journey:
            problems.missing(owner, "exit", [leg.exit_id for leg in a.journey.legs], state.exits)
            problems.missing(owner, "location", [a.journey.destination_id], state.locations)
        problems.missing(owner, "item", [*a.inventory, *a.trade_inventory], state.things)
        for slot, item_id in a.gear.items():
            thing = state.things.get(item_id)
            if slot not in slots:
                problems.append(f"{owner}: unknown gear slot {slot!r}")
            elif item_id not in a.inventory:
                problems.append(f"{owner}: equipped {item_id!r} is not in the inventory")
            elif thing is None or thing.gear_slot != slots[slot].type:
                problems.append(f"{owner}: {item_id!r} does not fit gear slot {slot!r}")
        implanted = [i for ids in a.implants.values() for i in ids]
        if len(set(implanted)) != len(implanted):
            problems.append(f"{owner}: an implant is installed twice")
        for slot, ids in a.implants.items():
            for item_id in ids:
                thing = state.things.get(item_id)
                if item_id not in a.inventory or thing is None:
                    problems.append(f"{owner}: implant {item_id!r} is not in the inventory")
                elif thing.implant_slot != slot:
                    problems.append(f"{owner}: {item_id!r} is not an implant for {slot!r}")


def _combat(state: GameState, problems: _Problems) -> None:
    if state.combat is None:
        return
    ids = [c.actor_id for c in state.combat.order]
    problems.missing("combat", "actor", ids, state.actors)
    if len(set(ids)) != len(ids):
        problems.append("combat: an actor has two places in the order")
    if not state.in_combat:
        problems.append("combat: an initiative order without a fight")
    if state.player_id not in ids:
        problems.append("combat: the player is not in the order")


def _holders(state: GameState) -> Iterable[tuple[str, Mapping[str, int]]]:
    for a in state.actors.values():
        yield f"actor {a.id}", a.inventory
        yield f"trade stock of {a.id}", a.trade_inventory
    for loc in state.locations.values():
        yield f"location {loc.id}", loc.things
    for t in state.things.values():
        yield f"container {t.id}", t.contents


def _things(state: GameState, problems: _Problems) -> None:
    holder_of: dict[str, str] = {}
    for holder, held in _holders(state):
        problems.missing(holder, "thing", held, state.things)
        for item_id in held:
            if item_id in holder_of:
                problems.append(f"thing {item_id!r} is held by {holder_of[item_id]} and {holder}")
            holder_of[item_id] = holder
    for item_id in state.things.keys() - holder_of.keys():
        problems.append(f"thing {item_id!r} is held by nobody")

    for t in state.things.values():
        parent, seen = holder_of.get(t.id), {t.id}  # containers must not contain themselves
        while parent and parent.startswith("container "):
            parent_id = parent.removeprefix("container ")
            if parent_id in seen:
                problems.append(f"thing {t.id!r} is inside itself")
                break
            seen.add(parent_id)
            parent = holder_of.get(parent_id)

    slot_types = {s.id for s in state.world.module_slot_types}
    for t in state.things.values():
        owner = f"thing {t.id}"
        for slot in t.module_slots:
            if slot.type not in slot_types:
                problems.append(f"{owner}: unknown module slot type {slot.type!r}")
        if t.module_type and t.module_type not in slot_types:
            problems.append(f"{owner}: unknown module type {t.module_type!r}")
        free = Counter(s.type for s in t.module_slots)
        for module_id in t.installed_module_ids:
            module = state.things.get(module_id)
            if module is None or module.module_type is None:
                problems.append(f"{owner}: installed {module_id!r} is not a module")
                continue
            free[module.module_type] -= 1
            if free[module.module_type] < 0:
                problems.append(f"{owner}: no free {module.module_type!r} slot for {module_id!r}")
            if holder_of.get(module_id) != holder_of.get(t.id):
                problems.append(f"{owner}: module {module_id!r} is held elsewhere")
    installed = [m for t in state.things.values() for m in t.installed_module_ids]
    if len(set(installed)) != len(installed):
        problems.append("a module is installed in two items")


def _world(state: GameState, problems: _Problems) -> None:
    for loc in state.locations.values():
        owner = f"location {loc.id}"
        # A stub may already belong to a region that is not generated yet (region entry).
        if loc.region_id not in state.regions and not (
            loc.is_stub and loc.region_id in state.region_stubs
        ):
            problems.append(f"{owner}: unknown region {loc.region_id!r}")
        problems.missing(owner, "faction", [loc.controlling_faction_id], state.factions)
        if loc.stub:
            problems.missing(owner, "location", [loc.stub.origin_location_id], state.locations)
            problems.missing(owner, "region stub", [loc.stub.region_stub_id], state.region_stubs)
        if loc.vehicle:
            v = loc.vehicle
            problems.missing(owner, "exit", [v.exit_id], state.exits)
            problems.missing(
                owner,
                "location",
                [
                    *v.destination_ids,
                    v.current_destination_id,
                    v.pending_destination.location_id if v.pending_destination else None,
                ],
                state.locations,
            )
    edges = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    for e in state.exits.values():
        owner = f"exit {e.id}"
        problems.missing(owner, "location", [e.from_location_id, e.to_location_id], state.locations)
        ends = [state.locations.get(e.from_location_id), state.locations.get(e.to_location_id)]
        # A stub gets its reverse edge when it is expanded (FP-062).
        settled = all(end is not None and not end.is_stub for end in ends)
        if e.bidirectional and settled and (e.to_location_id, e.from_location_id) not in edges:
            problems.append(f"{owner}: bidirectional but the reverse exit is missing")
    for r in state.regions.values():
        owner = f"region {r.id}"
        problems.missing(owner, "region", [r.parent_region_id], state.regions)
        problems.missing(owner, "location", [r.entrance_location_id], state.locations)
        problems.missing(owner, "faction", [r.controlling_faction_id], state.factions)
        seen, parent = {r.id}, r.parent_region_id
        while parent in state.regions:
            if parent in seen:
                problems.append(f"{owner}: region hierarchy has a cycle")
                break
            seen.add(parent)
            parent = state.regions[parent].parent_region_id
    for s in state.region_stubs.values():
        owner = f"region stub {s.id}"
        problems.missing(owner, "region", [s.source_region_id, s.parent_region_id], state.regions)
        problems.missing(
            owner, "location", [s.entrance_stub_id, s.exit_location_id], state.locations
        )
        problems.missing(owner, "faction", [s.controlling_faction_id], state.factions)
    for ev in state.scheduled_events.values():
        problems.missing(f"scheduled event {ev.id}", "location", [ev.location_id], state.locations)
        problems.missing(f"scheduled event {ev.id}", "region", [ev.region_id], state.regions)


def _story(state: GameState, problems: _Problems) -> None:
    for b in state.barter_sessions.values():
        problems.missing(f"barter session {b.id}", "actor", [b.npc_id], state.actors)
    for f in state.factions.values():
        problems.missing(f"faction {f.id}", "faction", f.relations, state.factions)
    for q in [*state.quests.values(), *state.quest_offers.values()]:
        owner = f"quest {q.id}"
        problems.missing(owner, "actor", [q.giver_id], state.actors)
        problems.missing(owner, "faction", q.rewards.faction_reputation, state.factions)
        problems.missing(owner, "actor", [d.actor_id for d in q.rewards.dispositions], state.actors)
    for t in state.mystery_threads.values():
        problems.missing(f"mystery thread {t.id}", "mystery box", t.box_ids, state.mystery_boxes)
