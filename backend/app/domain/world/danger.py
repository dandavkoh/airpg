"""Location danger and hostile arrivals (FP-073). Source: `LocationDanger.js`,
`LocationHostileArrivalService.js` (`buildArrivalPlan`), `defs/location_danger.yaml`.

Returning to a place that was visited before can bring hostiles back: the chance grows with
the time away (half-life curve per rating, capped) and the place's room for hostiles
(`generation_hints.hostiles` minus the hostiles alive there). The rating is the higher of the
wild danger (location + region modifier) and the controlling faction's (standing x violence).
The rolls use the campaign RNG. BUG-10: the plan, the generation and the commit happen in the
same move, so nothing has to survive between requests.
"""

from functools import cache
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel

from app.domain import defs
from app.domain.combat import is_hostile
from app.domain.world.time import GameTime

if TYPE_CHECKING:
    from app.domain.state import GameState

# legacy FACTION_DANGER_MATRIX[antagonism band][violence 1..5]
FACTION_DANGER = (
    (1, 1, 1, 1, 1),
    (1, 1, 1, 1, 2),
    (1, 1, 2, 3, 4),
    (1, 2, 3, 4, 5),
    (1, 2, 4, 5, 5),
    (1, 3, 4, 5, 5),
)
BANDS = [
    "dislikes_below",
    "unfriendly_below",
    "hostile_below",
    "severe_enemy_below",
    "extermination_below",
]
_UNITS = {"minute": 1, "minutes": 1, "hour": 60, "hours": 60, "day": 1440, "days": 1440}


class Curve(BaseModel):
    half_life_minutes: int | None
    cap: float


class DangerDefs(BaseModel):
    thresholds: dict[str, int]
    curves: dict[int, Curve]


@cache
def danger_defs() -> DangerDefs:
    raw = defs.load("location_danger")
    assert isinstance(raw, dict)
    curves = {}
    for rating, curve in raw["arrival_probability_by_rating"].items():
        half_life = curve["half_life"]
        if half_life is not None:  # our own defs file, "30 days" style (not player text)
            amount, unit = str(half_life).split()
            half_life = int(float(amount) * _UNITS[unit])
        curves[int(rating)] = Curve(half_life_minutes=half_life, cap=float(curve["cap"]))
    return DangerDefs(thresholds=raw["faction_standing_thresholds"], curves=curves)


def effective_danger(state: "GameState", location_id: str) -> int:
    loc = state.locations[location_id]
    region = state.regions.get(loc.region_id)
    return max(1, min(5, loc.danger_level + (region.danger_modifier if region else 0)))


def faction_rating(state: "GameState", location_id: str) -> int:
    faction = state.factions.get(state.locations[location_id].controlling_faction_id or "")
    if faction is None:
        return 1
    standing = state.actors[state.player_id].faction_standings.get(faction.id, 0)
    thresholds = danger_defs().thresholds
    band = sum(standing < thresholds[key] for key in BANDS)
    return FACTION_DANGER[band][max(1, min(5, faction.violence_level)) - 1]


def arrival_probability(rating: int, minutes_away: int) -> float:
    curve = danger_defs().curves[rating]
    if curve.half_life_minutes is None:
        return 0.0
    return curve.cap * (1 - 2 ** (-minutes_away / curve.half_life_minutes))


def room_for_hostiles(state: "GameState", location_id: str) -> int:
    capacity = state.locations[location_id].generation_hints.hostiles or 0
    here = [
        a
        for a in state.actors.values()
        if a.is_npc and a.location_id == location_id and not a.is_dead and is_hostile(state, a)
    ]
    return max(0, capacity - len(here))


class ArrivalPlan(BaseModel):
    location_id: str
    count: int  # at most this many hostiles arrive
    source: Literal["wild", "faction"]
    faction_id: str | None = None
    probability: float


def plan_arrival(
    state: "GameState", location_id: str, last_visited: GameTime | None
) -> ArrivalPlan | None:
    """Rolls whether hostiles came back while the player was away (only for a return to a
    visited place). Uses `state.rng` only when there is a chance at all."""
    if last_visited is None:
        return None
    room = room_for_hostiles(state, location_id)
    wild, faction = effective_danger(state, location_id), faction_rating(state, location_id)
    if room == 0 or wild == faction == 1:
        return None
    probability = arrival_probability(
        max(wild, faction), state.time.total_minutes - last_visited.total_minutes
    )
    if state.rng.randint(0, 999_999) / 1_000_000 >= probability:
        return None
    wild_weight = wild - 1
    roll = state.rng.randint(1, wild_weight + faction - 1)
    source: Literal["wild", "faction"] = "wild" if roll <= wild_weight else "faction"
    faction_id = (
        state.locations[location_id].controlling_faction_id if source == "faction" else None
    )
    return ArrivalPlan(
        location_id=location_id,
        count=room,
        source=source,
        faction_id=faction_id,
        probability=probability,
    )
