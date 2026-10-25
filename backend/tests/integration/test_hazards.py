"""Vehicles, location danger, hostile arrivals and hidden characters (FP-068, FP-073, FP-052,
BUG-10) with the legacy scenarios TIME-5 (`scenarios/long-time/`) and HIDE-1..8
(`scenarios/stealth-hidden/`)."""

import pytest

from app.ai.context import game_state
from app.ai.proposals import apply_all, apply_changes
from app.ai.schemas.changes import Hide, VehicleDeparts
from app.application.campaign_service import scene
from app.domain.characters.actor import Actor
from app.domain.combat import resolve
from app.domain.commands import (
    AdvanceTime,
    CheckHidden,
    DepartVehicle,
    MoveActor,
    SetCondition,
    SetHidden,
    TryToHide,
)
from app.domain.encounter import AttackSpec, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.world import danger
from app.domain.world.exits import Exit
from app.domain.world.location import GenerationHints, Location, PendingDestination, VehicleInfo
from app.domain.world.routes import fast_travel_route
from app.domain.world.time import GameTime
from app.domain.world.vehicles import aboard, arrive_due
from tests.factories import small_state
from tests.unit.ai.test_proposals import with_cart

RULES = CampaignRules()


# --- vehicles (FP-068, TIME-5) -------------------------------------------------------------


def _underway() -> GameState:
    state = with_cart()
    state.actors["hero"].location_id = "cart"
    applied = apply_changes(
        state,
        [
            VehicleDeparts(
                type="vehicle_departs",
                vehicle_id="cart",
                destination_id="kitchen",
                travel_minutes=10,
            )
        ],
        RULES,
    )
    assert applied.rejected == []
    return applied.state


@pytest.mark.feature("FP-068")
def test_time5_a_vehicle_arrives_exactly_once_when_its_time_comes() -> None:
    state = _underway()
    cart = state.locations["cart"].vehicle
    assert cart is not None and cart.arrival == state.time.plus(10)
    assert not [e for e in state.exits.values() if "cart" in (e.from_location_id, e.to_location_id)]
    state = apply_all(state, [AdvanceTime(minutes=9)], RULES)
    assert state.locations["cart"].vehicle.arrival is not None  # one minute before the ETA
    state = apply_all(state, [AdvanceTime(minutes=1)], RULES)
    docked = state.locations["cart"].vehicle
    assert docked.arrival is None and docked.current_destination_id == "kitchen"
    pairs = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    assert {("cart", "kitchen"), ("kitchen", "cart")} <= pairs
    assert docked.exit_id in state.exits
    state = apply_all(state, [AdvanceTime(minutes=60)], RULES)
    assert [h.kind for h in state.history].count("vehicle-arrived") == 1
    reloaded = GameState.model_validate_json(state.model_dump_json(), strict=True)
    assert reloaded == state


@pytest.mark.feature("FP-068")
def test_a_vehicle_that_arrives_in_another_region_belongs_to_it() -> None:
    """Legacy `moveLocationVehicleToDestinationRegionIfNeeded`: the cart that docks at the
    cellar is part of the cellars now (maps, region of the scene)."""
    state = with_cart()
    state.locations["cart"].vehicle.destination_ids.append("cellar")  # type: ignore[union-attr]
    trip = [DepartVehicle(vehicle_id="cart", destination_id="cellar", minutes=5)]
    state = apply_all(state, [*trip, AdvanceTime(minutes=5)], RULES)
    assert state.locations["cart"].region_id == "cellars"


@pytest.mark.feature("FP-068")
def test_aboard_a_huge_vehicle_anywhere_in_its_region() -> None:
    """A "huge" vehicle is a region whose entrance docks (legacy `Region.vehicleInfo`): from
    any of its rooms the player can set off, it stays its own region on arrival."""
    state = small_state()
    state.regions["cellars"].entrance_location_id = "cellar"
    state.locations["cellar"].vehicle = VehicleInfo(
        whole_region=True,
        destination_ids=["kitchen", "square"],
        current_destination_id="kitchen",
        exit_id="cellar-to-kitchen",
    )
    state.exits["cellar-to-kitchen"] = Exit(
        id="cellar-to-kitchen", from_location_id="cellar", to_location_id="kitchen", name="Up"
    )
    state.locations["hold"] = Location(id="hold", name="Hold", region_id="cellars")
    for a, b in (("cellar", "hold"), ("hold", "cellar")):
        state.exits[f"{a}-{b}"] = Exit(id=f"{a}-{b}", from_location_id=a, to_location_id=b, name=b)
    state.actors["hero"].location_id = "hold"
    assert aboard(state, "hold") == "cellar" and aboard(state, "square") is None
    assert '<vehicle id="cellar"' in game_state(state)  # the narrator sees it from the hold
    assert scene(state, CampaignRules()).aboard == state.locations["cellar"]
    change = VehicleDeparts(
        type="vehicle_departs", vehicle_id="cellar", destination_id="square", travel_minutes=5
    )
    applied = apply_changes(state, [change], RULES)
    assert applied.rejected == []
    arrived = apply_all(applied.state, [AdvanceTime(minutes=5)], RULES)
    deck = arrived.locations["cellar"]
    assert deck.vehicle.current_destination_id == "square" and deck.region_id == "cellars"  # type: ignore[union-attr]
    assert ("hold", "cellar") in {
        (e.from_location_id, e.to_location_id) for e in arrived.exits.values()
    }


@pytest.mark.feature("FP-068")
def test_nobody_boards_or_leaves_while_underway() -> None:
    state = _underway()
    with pytest.raises(RuleViolation):  # no way out: routes do not leave a moving vehicle
        fast_travel_route(state, "square")
    again = apply_changes(
        state,
        [
            VehicleDeparts(
                type="vehicle_departs", vehicle_id="cart", destination_id="square", travel_minutes=5
            )
        ],
        RULES,
    )
    assert [r.code for r in again.rejected] == ["underway"]
    elsewhere = with_cart()
    elsewhere.actors["hero"].location_id = "kitchen"  # neither aboard nor where it stands
    far = apply_changes(
        elsewhere,
        [
            VehicleDeparts(
                type="vehicle_departs",
                vehicle_id="cart",
                destination_id="kitchen",
                travel_minutes=5,
            )
        ],
        RULES,
    )
    assert [r.code for r in far.rejected] == ["not_present"]


def test_an_arrival_at_an_unexplored_place_waits_for_its_way_back() -> None:
    state = with_cart()
    cart = state.locations["cart"].vehicle
    assert cart is not None
    cart.destination_ids.append("store-door")
    state.exits = {k: e for k, e in state.exits.items() if "cart" not in k}
    cart.current_destination_id, cart.exit_id = None, None
    cart.pending_destination = PendingDestination(location_id="store-door")
    cart.departure, cart.arrival = state.time, state.time
    arrive_due(state)
    pairs = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    assert ("cart", "store-door") in pairs and ("store-door", "cart") not in pairs


# --- danger and hostile arrivals (FP-073, BUG-10) -------------------------------------------


def _dangerous(level: int = 5) -> GameState:
    state = small_state()
    state.locations["kitchen"].danger_level = level
    state.locations["kitchen"].generation_hints = GenerationHints(hostiles=2)
    return state


@pytest.mark.feature("FP-073")
def test_danger_rating_curve_and_faction_matrix_follow_legacy() -> None:
    state = _dangerous(4)
    state.regions["village"].danger_modifier = 3
    assert danger.effective_danger(state, "kitchen") == 5  # clamped 1..5
    assert danger.arrival_probability(1, 10**6) == 0
    assert danger.arrival_probability(5, 12 * 60) == pytest.approx(0.4)  # half the 0.8 cap
    assert danger.arrival_probability(2, 0) == 0
    state.locations["kitchen"].controlling_faction_id = "hearth"
    state.factions["hearth"].violence_level = 5
    for standing, rating in ((0, 1), (-1, 2), (-30, 4), (-90, 5)):
        state.actors["hero"].faction_standings["hearth"] = standing
        assert danger.faction_rating(state, "kitchen") == rating


def _seed_below(threshold: float) -> Rng:
    for seed in range(1000):
        probe = Rng.from_seed(seed)
        if probe.randint(0, 999_999) / 1_000_000 < threshold:
            return Rng.from_seed(seed)
    raise AssertionError


@pytest.mark.feature("FP-073")
def test_hostiles_return_only_to_a_visited_place_with_room() -> None:
    state = _dangerous()
    long_ago = GameTime(day_index=0, minute=0)
    assert danger.plan_arrival(state, "kitchen", None) is None  # first visit
    state.rng = _seed_below(0.5)
    rng = state.rng.model_copy()
    plan = danger.plan_arrival(state, "kitchen", long_ago)
    assert plan is not None and plan.count == 2 and plan.source == "wild"
    assert state.rng != rng  # the rolls are part of the campaign state
    full = _dangerous()
    for i in range(2):
        full.actors[f"brute-{i}"] = full.actors["mira"].model_copy(
            update={
                "id": f"brute-{i}",
                "location_id": "kitchen",
                "is_hostile": True,
                "party_member_ids": [],
                "dispositions": {},
            }
        )
    assert danger.room_for_hostiles(full, "kitchen") == 0
    unchanged = full.rng.model_copy()
    assert danger.plan_arrival(full, "kitchen", long_ago) is None
    assert full.rng == unchanged  # no chance, no roll


# --- hidden characters (FP-052, HIDE-*) ---------------------------------------------------------


def _scout(state: GameState, hiding: int, **fields: object) -> Actor:
    scout = state.actors["mira"].model_copy(
        update={
            "id": "scout",
            "name": "Scout",
            "hidden_from_player": True,
            "party_member_ids": [],
            "dispositions": {},
            "relationships": {},
            "skills": {"stealth": hiding},
        }
        | fields,
        deep=True,
    )
    scout.attributes["dexterity"] = 10 + hiding
    state.actors["scout"] = scout
    return scout


@pytest.mark.feature("FP-052")
def test_hide1_hide7_one_automatic_check_on_the_first_shared_place() -> None:
    state = small_state()
    _scout(state, 40)  # far beyond the player's perception
    rng = state.rng.model_copy()
    state = apply_all(state, [CheckHidden(seen_before=[])], RULES)
    assert state.actors["scout"].hidden_from_player and state.rng != rng  # HIDE-1: one roll
    rng = state.rng.model_copy()
    state = apply_all(state, [CheckHidden(seen_before=["scout"])], RULES)
    assert state.rng == rng  # already sharing the place: no second check
    # HIDE-7: it leaves and comes back, still hidden, and gets one new check
    state = apply_all(state, [MoveActor(actor_id="scout", location_id="kitchen")], RULES)
    state = apply_all(state, [MoveActor(actor_id="scout", location_id="square")], RULES)
    assert state.actors["scout"].hidden_from_player
    easy = state.model_copy(deep=True)
    easy.actors["scout"].skills["stealth"], easy.actors["scout"].attributes["dexterity"] = 0, 1
    easy.actors["hero"].attributes["wisdom"] = 40
    noticed = apply_all(easy, [CheckHidden(seen_before=[])], RULES)
    assert not noticed.actors["scout"].hidden_from_player
    assert noticed.history[-1].kind == "npc-noticed"


@pytest.mark.feature("FP-052")
def test_hide4_a_visible_character_hides_only_when_its_roll_wins() -> None:
    sneaky = small_state()
    _scout(sneaky, 40, hidden_from_player=False)
    applied = apply_changes(sneaky, [Hide(type="hide", actor_id="scout")], RULES)
    assert applied.rejected == [] and applied.state.actors["scout"].hidden_from_player
    clumsy = small_state()
    _scout(clumsy, 0, hidden_from_player=False)
    clumsy.actors["scout"].attributes["dexterity"] = 1
    clumsy.actors["hero"].attributes["wisdom"] = 40
    failed = apply_all(clumsy, [TryToHide(actor_id="scout")], RULES)
    assert not failed.actors["scout"].hidden_from_player


@pytest.mark.feature("FP-052")
def test_hide5_hide6_attacking_or_dying_reveals_for_good() -> None:
    state = small_state()
    _scout(state, 5)
    spec = AttackSpec(attacker_id="scout", targets=[TargetSpec(target_id="hero")])
    _, commands = resolve(state.model_copy(deep=True), spec, RULES, "square")
    assert SetHidden(actor_id="scout", hidden=False) in commands  # hit or miss
    dead = apply_all(state, [SetCondition(actor_id="scout", outcome="dead")], RULES)
    assert not dead.actors["scout"].hidden_from_player
    for command in (SetHidden(actor_id="scout", hidden=True), TryToHide(actor_id="scout")):
        with pytest.raises(RuleViolation):
            apply_all(dead, [command], RULES)


@pytest.mark.feature("FP-052")
def test_hide8_concealment_survives_save_and_reload() -> None:
    state = small_state()
    _scout(state, 5)
    reloaded = GameState.model_validate_json(state.model_dump_json(), strict=True)
    assert reloaded.actors["scout"].hidden_from_player
