"""Living world, part one (NF-14): daily routines and NPC movement over exits. Legacy had no
counterpart (only AI notes for absent NPCs, FP-029).

The tick runs whenever time advances. An NPC with a routine heads for the place its routine
names for the current part of the day, leaves a little after the part begins (a stable offset
per NPC and day, so the campaign RNG is not touched) and walks exit by exit; every exit takes
its travel time. Party members, the dead and the disabled stay put. Who comes or goes where
the player is becomes a history entry.
"""

import zlib
from itertools import pairwise

from pydantic import BaseModel

from app.domain.characters.actor import Actor, Journey, Leg, Sighting
from app.domain.ids import Id
from app.domain.state import GameState
from app.domain.world.clock import Segment, date_of, segment_of
from app.domain.world.routes import shortest_route
from app.domain.world.time import MINUTES_PER_DAY, GameTime

DEPARTURE_SPREAD = 30  # minutes after a part of the day begins


class WhileAway(BaseModel):
    """FP-028: what changed at a place while the player was away (legacy prompt
    `while-you-were-away`); facts only, the client and the narrator tell them."""

    minutes: int  # since the player was last here
    left: list[Id] = []  # seen here last time, elsewhere now
    arrived: list[Id] = []  # here now, not seen here last time
    entry_ids: list[Id] = []  # history recorded here meanwhile (offscreen, events ...)


class Movement(BaseModel):
    actor_id: Id
    from_location_id: Id
    to_location_id: Id
    at: GameTime


def departure_offset(actor_id: str, day: int) -> int:
    return zlib.crc32(f"{actor_id}:{day}".encode()) % DEPARTURE_SPREAD


def segment_start(state: GameState, time: GameTime) -> GameTime:
    """When the part of the day that is current at `time` began."""
    starts = state.calendar.segments.model_dump()
    segment = segment_of(time.minute, state.calendar.segments)
    start = starts[segment.value]
    day = time.day_index if start <= time.minute else time.day_index - 1  # night before dawn
    return GameTime.from_total_minutes(max(0, day * MINUTES_PER_DAY + start))


def wanted_place(state: GameState, npc: Actor, time: GameTime) -> str | None:
    if npc.routine is None:
        return None
    segment = Segment(segment_of(time.minute, state.calendar.segments))
    return npc.routine.target(segment, date_of(state.calendar, time).season)


def simulated(state: GameState) -> list[Actor]:
    party = set(state.actors[state.player_id].party_member_ids)
    return [
        a
        for _, a in sorted(state.actors.items())
        if a.is_npc
        and (a.routine or a.journey)
        and a.id not in party
        and not a.is_dead
        and not a.is_incapacitated
        and a.health > 0
        and a.location_id
    ]


def plan(
    state: GameState, npc: Actor, target: str, depart: GameTime, *, errand: bool = False
) -> Journey | None:
    route = shortest_route(state, npc.location_id or "", target, explored_only=False)
    if route is None or not route.steps:
        return None
    legs, clock = [], depart.total_minutes
    for step in route.steps:
        clock += step.travel_minutes
        legs.append(
            Leg(
                exit_id=step.exit_id,
                to_location_id=step.to_location_id,
                arrives=GameTime.from_total_minutes(clock),
            )
        )
    return Journey(destination_id=target, legs=legs, errand=errand)


def tick(state: GameState, before: GameTime, after: GameTime) -> list[Movement]:
    """Moves routine NPCs for the time from `before` to `after` (in place); deterministic.
    A long jump is walked part of the day by part of the day (B8-14), so it ends where
    advancing in small steps would."""
    starts = state.calendar.segments.model_dump().values()
    marks = sorted(
        day * MINUTES_PER_DAY + start
        for day in range(before.day_index, after.day_index + 1)
        for start in starts
        if before.total_minutes < day * MINUTES_PER_DAY + start < after.total_minutes
    )
    moves: list[Movement] = []
    for start, end in pairwise([before.total_minutes, *marks, after.total_minutes]):
        moves += _step(state, GameTime.from_total_minutes(start), GameTime.from_total_minutes(end))
    return moves


def _step(state: GameState, before: GameTime, after: GameTime) -> list[Movement]:
    moves: list[Movement] = []
    for npc in simulated(state):
        errand = npc.journey is not None and npc.journey.errand  # its own goal comes first
        if not errand:
            target = wanted_place(state, npc, after)
            if target is None:
                continue
            if npc.journey is None or npc.journey.destination_id != target:
                npc.journey = None
                if npc.location_id != target:
                    start = segment_start(state, after)
                    depart = max(
                        before.total_minutes,
                        start.total_minutes + departure_offset(npc.id, start.day_index),
                    )
                    npc.journey = plan(state, npc, target, GameTime.from_total_minutes(depart))
        journey = npc.journey
        while (
            journey
            and journey.legs
            and journey.legs[0].arrives.total_minutes <= after.total_minutes
        ):
            leg = journey.legs.pop(0)
            moves.append(
                Movement(
                    actor_id=npc.id,
                    from_location_id=npc.location_id or "",
                    to_location_id=leg.to_location_id,
                    at=leg.arrives,
                )
            )
            npc.previous_location_id, npc.location_id = npc.location_id, leg.to_location_id
        if journey is not None and not journey.legs:
            npc.journey = None
    return moves


def sight(state: GameState) -> None:
    """Legacy `recordLastSeenByPlayer`: the player sees who is with them (in place)."""
    here = state.actors[state.player_id].location_id
    for a in state.actors.values():
        if a.is_npc and here and a.location_id == here and not a.hidden_from_player:
            a.last_seen = Sighting(location_id=here, time=state.time)


def while_away(state: GameState, location_id: str, threshold: int) -> WhileAway | None:
    """On arrival, before the player looks around: None for a first visit or a return
    within `threshold` minutes (legacy `while_you_were_away_threshold_minutes`)."""
    place = state.locations[location_id]
    if not place.visited or place.last_visited is None:
        return None
    minutes = state.time.total_minutes - place.last_visited.total_minutes
    if minutes < threshold:
        return None
    player = state.actors[state.player_id]
    origin = state.locations.get(player.previous_location_id or "")
    came_along = (
        Sighting(location_id=origin.id, time=origin.last_visited)
        if origin and origin.last_visited
        else None
    )
    npcs = [a for _, a in sorted(state.actors.items()) if a.is_npc]
    seen_here = {a.id for a in npcs if a.last_seen and a.last_seen.location_id == location_id}
    return WhileAway(
        minutes=minutes,
        left=[a.id for a in npcs if a.id in seen_here and a.location_id != location_id],
        arrived=[
            a.id
            for a in npcs
            if a.location_id == location_id
            and a.id not in seen_here
            and not a.hidden_from_player
            and a.last_seen != came_along
        ],
        entry_ids=[
            h.id
            for h in state.history
            if h.location_id == location_id
            and h.time
            and h.time.total_minutes > place.last_visited.total_minutes
        ],
    )
