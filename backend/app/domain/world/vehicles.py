"""Vehicles (FP-068). Source: `VehicleInfo.js`, `api.js` `processDueVehicleArrivals`.

A vehicle is a location with `VehicleInfo`. Docked, one exit pair links it with the place it
stands at (`exit_id`). Underway it has no exits, so nobody boards or leaves and routes do not
pass through it; time decides the arrival (TIME-5), exactly once, inside `AdvanceTime`. A
"huge" vehicle is a whole region whose entrance carries the `VehicleInfo` (`whole_region`):
only the entrance docks, the rooms behind it travel along.
"""

from typing import TYPE_CHECKING

from app.domain.errors import RuleViolation
from app.domain.ids import new_id
from app.domain.world.exits import Exit
from app.domain.world.location import PendingDestination, VehicleInfo

if TYPE_CHECKING:
    from app.domain.state import GameState

DOCK_MINUTES = 1  # boarding or leaving a docked vehicle


def vehicle(state: "GameState", location_id: str) -> VehicleInfo:
    found = state.locations.get(location_id)
    if found is None:
        raise RuleViolation("unknown_reference", f"unknown location {location_id!r}")
    if found.vehicle is None:
        raise RuleViolation("not_a_vehicle", f"{location_id!r} is not a vehicle")
    return found.vehicle


def aboard(state: "GameState", location_id: str | None) -> str | None:
    """The vehicle someone at `location_id` is aboard: the place itself, or the entrance of
    a vehicle region they are in."""
    here = state.locations.get(location_id or "")
    if here is None:
        return None
    if here.vehicle is not None:
        return here.id
    region = state.regions.get(here.region_id)
    entrance = state.locations.get(region.entrance_location_id or "") if region else None
    if entrance is not None and entrance.vehicle is not None and entrance.vehicle.whole_region:
        return entrance.id
    return None


def depart(state: "GameState", vehicle_id: str, destination_id: str, minutes: int) -> None:
    info = vehicle(state, vehicle_id)
    if info.arrival is not None:
        raise RuleViolation("underway", f"{vehicle_id!r} is already underway")
    if destination_id not in state.locations or destination_id in (
        vehicle_id,
        info.current_destination_id,
    ):
        raise RuleViolation("unknown_reference", f"no destination {destination_id!r}")
    if info.destination_ids and destination_id not in info.destination_ids:
        raise RuleViolation(
            "not_a_destination", f"{vehicle_id!r} does not go to {destination_id!r}"
        )
    for e in list(state.exits.values()):  # undock: boarding and leaving end here
        if vehicle_id in (e.from_location_id, e.to_location_id) and info.current_destination_id in (
            e.from_location_id,
            e.to_location_id,
        ):
            del state.exits[e.id]
    info.exit_id, info.current_destination_id = None, None
    info.pending_destination = PendingDestination(
        location_id=destination_id, region_id=state.locations[destination_id].region_id
    )
    info.departure, info.arrival = state.time, state.time.plus(minutes)


def arrive_due(state: "GameState") -> list[tuple[str, str]]:
    """Docks every vehicle whose arrival time has come; returns (vehicle id, destination)."""
    arrived = []
    for loc in state.locations.values():
        info = loc.vehicle
        if (
            info is None
            or info.arrival is None
            or info.arrival.total_minutes > state.time.total_minutes
        ):
            continue
        assert info.pending_destination is not None
        target = state.locations[info.pending_destination.location_id]
        forward = Exit(
            id=new_id(f"{loc.id}-to-{target.id}", state.exits, "exit"),
            from_location_id=loc.id,
            to_location_id=target.id,
            name=target.name,
            travel_minutes=DOCK_MINUTES,
        )
        state.exits[forward.id] = forward
        if not target.is_stub:  # a stub gets the way back when it is expanded (FP-062)
            back = forward.model_copy(
                update={
                    "id": new_id(f"{target.id}-to-{loc.id}", state.exits, "exit"),
                    "from_location_id": target.id,
                    "to_location_id": loc.id,
                    "name": loc.name,
                    "is_vehicle": True,
                }
            )
            state.exits[back.id] = back
        info.exit_id, info.current_destination_id = forward.id, target.id
        info.pending_destination = info.departure = info.arrival = None
        if not info.whole_region and target.region_id in state.regions and not target.is_stub:
            loc.region_id = target.region_id  # legacy moveLocationVehicleToDestinationRegion
        arrived.append((loc.id, target.id))
    return arrived
