"""Shortest routes and fast travel (FP-065, BUG-08). Source: `Location.js`
`findShortestTravelRoute` (Dijkstra over directed exits), `/api/player/fast-travel-preview`.

Legacy checked "visited" and reachability only in the client and used 0 minutes when there
was no route (BUG-08). Here the server refuses: the destination must be visited, and the
route may only pass explored locations.
"""

import heapq

from pydantic import BaseModel

from app.domain.errors import RuleViolation
from app.domain.ids import Id
from app.domain.state import GameState


class Step(BaseModel):
    exit_id: Id
    from_location_id: Id
    to_location_id: Id
    travel_minutes: int


class Route(BaseModel):
    origin_id: Id
    destination_id: Id
    travel_minutes: int
    steps: list[Step]


def shortest_route(
    state: GameState, origin: str, destination: str, *, explored_only: bool = True
) -> Route | None:
    """Dijkstra over explored locations (NPCs may also pass stubs: `explored_only=False`);
    ties by exit id keep it deterministic."""
    if origin == destination:
        return Route(origin_id=origin, destination_id=destination, travel_minutes=0, steps=[])
    by_origin: dict[str, list[tuple[str, str, int]]] = {}
    for e in sorted(state.exits.values(), key=lambda e: e.id):
        end = state.locations.get(e.to_location_id)
        if end is not None and not (explored_only and end.is_stub):
            by_origin.setdefault(e.from_location_id, []).append(
                (e.id, e.to_location_id, e.travel_minutes)
            )
    best: dict[str, int] = {origin: 0}
    previous: dict[str, tuple[str, str, int]] = {}  # node -> (exit id, from, minutes)
    queue: list[tuple[int, str]] = [(0, origin)]
    while queue:
        distance, node = heapq.heappop(queue)
        if node == destination:
            break
        if distance > best.get(node, distance):
            continue
        for exit_id, target, minutes in by_origin.get(node, []):
            candidate = distance + minutes
            if candidate < best.get(target, candidate + 1):
                best[target] = candidate
                previous[target] = (exit_id, node, minutes)
                heapq.heappush(queue, (candidate, target))
    if destination not in previous:
        return None
    steps: list[Step] = []
    node = destination
    while node != origin:
        exit_id, source, minutes = previous[node]
        steps.append(
            Step(
                exit_id=exit_id,
                from_location_id=source,
                to_location_id=node,
                travel_minutes=minutes,
            )
        )
        node = source
    steps.reverse()
    return Route(
        origin_id=origin, destination_id=destination, travel_minutes=best[destination], steps=steps
    )


def fast_travel_route(state: GameState, destination: str) -> Route:
    """The route for fast travel, or a rule violation (FAST-7): unknown, unvisited or
    unreachable destinations are refused before anything changes."""
    here = state.actors[state.player_id].location_id
    target = state.locations.get(destination)
    if here is None or target is None:
        raise RuleViolation("unknown_reference", f"unknown destination {destination!r}")
    if destination == here:
        raise RuleViolation("already_here", "the player is already there")
    if target.is_stub or not target.visited:
        raise RuleViolation("not_visited", f"{target.name!r} has not been visited")
    route = shortest_route(state, here, destination)
    if route is None:
        raise RuleViolation("no_route", f"no known route to {target.name!r}")
    return route
