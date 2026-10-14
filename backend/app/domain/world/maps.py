"""Map data (FP-066). Source: `api.js` `GET /api/map/region`, `GET /api/map/world`.

Nodes and edges only; layout and drawing belong to the client (Cytoscape, FP-146).
"""

from pydantic import BaseModel

from app.domain.ids import Id
from app.domain.state import GameState


class MapNode(BaseModel):
    id: Id
    name: str
    region_id: Id
    visited: bool
    favorite: bool
    stub: bool
    here: bool


class MapEdge(BaseModel):
    exit_id: Id
    from_id: Id
    to_id: Id
    travel_minutes: int
    leaves_region: bool


class RegionMap(BaseModel):
    region_id: Id
    nodes: list[MapNode]
    edges: list[MapEdge]


class RegionNode(BaseModel):
    id: Id
    name: str
    parent_region_id: Id | None
    visited: bool  # any location in it was visited
    here: bool
    pending: bool  # a planned region that is not generated yet


class RegionLink(BaseModel):
    from_id: Id
    to_id: Id


class WorldMap(BaseModel):
    regions: list[RegionNode]
    links: list[RegionLink]


def _node(state: GameState, location_id: str) -> MapNode:
    loc = state.locations[location_id]
    return MapNode(
        id=loc.id,
        name=loc.name,
        region_id=loc.region_id,
        visited=loc.visited,
        favorite=loc.favorite,
        stub=loc.is_stub,
        here=state.actors[state.player_id].location_id == loc.id,
    )


def region_map(state: GameState, region_id: str) -> RegionMap:
    """The region's locations plus the neighbours its exits lead to."""
    inside = {loc.id for loc in state.locations.values() if loc.region_id == region_id}
    edges = [
        MapEdge(
            exit_id=e.id,
            from_id=e.from_location_id,
            to_id=e.to_location_id,
            travel_minutes=e.travel_minutes,
            leaves_region=e.to_location_id not in inside,
        )
        for e in sorted(state.exits.values(), key=lambda e: e.id)
        if e.from_location_id in inside
    ]
    shown = sorted(inside | {e.to_id for e in edges})
    return RegionMap(region_id=region_id, nodes=[_node(state, i) for i in shown], edges=edges)


def world_map(state: GameState) -> WorldMap:
    here = state.actors[state.player_id].location_id
    here_region = state.locations[here].region_id if here else None
    visited = {loc.region_id for loc in state.locations.values() if loc.visited}
    regions = [
        RegionNode(
            id=r.id,
            name=r.name,
            parent_region_id=r.parent_region_id,
            visited=r.id in visited,
            here=r.id == here_region,
            pending=False,
        )
        for r in state.regions.values()
    ]
    regions += [
        RegionNode(
            id=s.id,
            name=s.name,
            parent_region_id=s.parent_region_id,
            visited=False,
            here=False,
            pending=True,
        )
        for s in state.region_stubs.values()
    ]
    pairs = {
        (state.locations[e.from_location_id].region_id, state.locations[e.to_location_id].region_id)
        for e in state.exits.values()
    }
    links = [RegionLink(from_id=a, to_id=b) for a, b in sorted(pairs) if a != b]
    return WorldMap(regions=sorted(regions, key=lambda r: r.id), links=links)
