"""ProposedChange → validation → commands → atomic application (FP-012, FP-013, TI-03, TI-15).

Every change type is tested valid, with an invalid reference, with a broken bound and with a
type error (localized values included). The fixture: the player `hero` and the NPC `mira` at
`square`; hero holds `tea` x3 and the equipped `sword`; `chest` (scenery) stands at `square`.
"""

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.ai.proposals import apply_changes
from app.ai.schemas.changes import AnyChange, ChangeList
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.world.exits import Exit
from app.domain.world.location import Location, VehicleInfo
from tests.factories import small_state

RULES = CampaignRules()
LEARN = {
    "type": "spell_learned",
    "actor_id": "hero",
    "name": "Frost Touch",
    "description": "Cold.",
    "mana_usage": "low",
    "effect_summary": "Chills.",
}
CHANGE = TypeAdapter(AnyChange)
State = GameState
Check = Callable[[State, State], object]


def run(*changes: dict[str, Any], state: State | None = None) -> tuple[State, Any]:
    before = state or small_state()
    parsed = [CHANGE.validate_python(c, strict=False) for c in changes]
    result = apply_changes(before, parsed, RULES)
    return before, result


VALID: dict[str, tuple[dict[str, Any], Check]] = {
    "item_used": (
        {"type": "item_used", "thing_id": "tea", "target_actor_id": "mira"},
        lambda b, a: [e.id for e in a.actors["mira"].status_effects] == ["warmed"],
    ),
    "defeated_enemy": (
        {"type": "defeated_enemy", "actor_id": "mira"},
        lambda b, a: a.actors["hero"].experience == 50,  # max(25, 50 * 1); level 1: unscaled
    ),
    "condition": (
        {"type": "condition", "actor_id": "mira", "outcome": "dead"},
        lambda b, a: a.actors["mira"].is_dead and a.actors["mira"].health == 0,
    ),
    "new_skill": (
        {"type": "new_skill", "name": "Fishing", "attribute": "wisdom"},
        lambda b, a: (
            a.skills["fishing"].attribute == "wisdom" and "fishing" not in a.actors["hero"].skills
        ),
    ),
    "item_appear": (
        {"type": "item_appear", "name": "Old Map", "quantity": 2},
        lambda b, a: a.locations["square"].things["old-map"] == 2 and "old-map" in a.things,
    ),
    "pick_up": (
        {"type": "pick_up", "actor_id": "hero", "thing_id": "chest"},
        lambda b, a: (
            "chest" in a.actors["hero"].inventory and "chest" not in a.locations["square"].things
        ),
    ),
    "drop": (
        {"type": "drop", "actor_id": "hero", "thing_id": "tea", "quantity": 1},
        lambda b, a: (
            a.actors["hero"].inventory["tea"] == 2 and a.locations["square"].things["tea-2"] == 1
        ),
    ),
    "transfer": (
        {
            "type": "transfer",
            "from_actor_id": "hero",
            "to_actor_id": "mira",
            "thing_id": "tea",
            "quantity": 3,
        },
        lambda b, a: (
            a.actors["mira"].inventory == {"tea": 3} and "tea" not in a.actors["hero"].inventory
        ),
    ),
    "consume": (
        {"type": "consume", "thing_id": "tea", "quantity": 3},
        lambda b, a: "tea" not in a.things and "tea" not in a.actors["hero"].inventory,
    ),
    "damage": (
        {"type": "damage", "actor_id": "hero", "severity": "low"},
        lambda b, a: a.actors["hero"].health == b.actors["hero"].health - 3,  # round(10 * .25)
    ),
    "heal": (
        {"type": "heal", "actor_id": "mira", "magnitude": "all"},
        lambda b, a: a.actors["mira"].health > b.actors["mira"].health,
    ),
    "status_gained": (
        {"type": "status_gained", "actor_id": "mira", "name": "Soaked", "minutes": 30},
        lambda b, a: a.actors["mira"].status_effects[-1].remaining_minutes == 30,
    ),
    "status_lost": (
        {"type": "status_lost", "actor_id": "hero", "effect_id": "warmed"},
        lambda b, a: a.actors["hero"].status_effects == [],
    ),
    "need": (
        {
            "type": "need",
            "actor_id": "hero",
            "bar_id": "food",
            "direction": "increase",
            "magnitude": "all",
        },
        lambda b, a: a.actors["hero"].need_bars["food"] == 1000,
    ),
    "currency": (
        {"type": "currency", "amount": 25},
        lambda b, a: a.actors["hero"].currency == 25,
    ),
    "xp": (
        {"type": "xp", "amount": 40},
        lambda b, a: a.actors["hero"].experience == 40 and a.actors["mira"].experience == 40,
    ),
    "npc_appear": (
        {"type": "npc_appear", "name": "Gate Guard", "is_hostile": True},
        lambda b, a: (
            a.actors["gate-guard"].location_id == "square" and a.actors["gate-guard"].is_npc
        ),
    ),
    "npc_arrival": (
        {"type": "npc_arrival", "actor_id": "mira"},
        lambda b, a: a.actors["mira"].location_id == "square",
    ),
    "npc_departure": (
        {"type": "npc_departure", "actor_id": "mira", "location_id": "kitchen"},
        lambda b, a: (
            a.actors["mira"].location_id == "kitchen" and a.actors["hero"].party_member_ids == []
        ),
    ),
    "new_exit": (
        {"type": "new_exit", "name": "Old Well", "travel_minutes": 3},
        lambda b, a: (
            a.locations["old-well"].is_stub
            and any(e.to_location_id == "old-well" for e in a.exits.values())
        ),
    ),
    "time_passed": (
        {"type": "time_passed", "minutes": 90},
        lambda b, a: a.time.total_minutes == b.time.total_minutes + 90,
    ),
    "quest_received": (
        {"type": "quest_received", "name": "Find the Cat", "objectives": ["Search the square"]},
        lambda b, a: (
            a.quest_offers["find-the-cat"].objectives[0].id == "o1"
            and "find-the-cat" not in a.quests
        ),
    ),
    "objective_completed": (
        {"type": "objective_completed", "quest_id": "broth", "objective_id": "obj-1"},
        lambda b, a: a.quests["broth"].completed,
    ),
    "disposition": (
        {"type": "disposition", "actor_id": "mira", "kind": "platonic", "direction": "increase"},
        lambda b, a: a.actors["mira"].dispositions["hero"] == {"trust": 16, "platonic": 4},
    ),
    "hostile_to_friendly": (
        {"type": "hostile_to_friendly", "actor_id": "mira"},
        lambda b, a: not a.actors["mira"].is_hostile,
    ),
    "relationship": (
        {"type": "relationship", "actor_id": "mira", "target_id": "tom", "label": "trusts him"},
        lambda b, a: (
            a.actors["mira"].relationships["tom"] == "trusts him"
            and "mira" not in a.actors["tom"].relationships
        ),
    ),
    "faction_reputation": (
        {
            "type": "faction_reputation",
            "faction_id": "hearth",
            "direction": "increase",
            "size": "large",
        },
        lambda b, a: a.actors["hero"].faction_standings["hearth"] == 9,
    ),
    "party": (
        {"type": "party", "actor_id": "mira", "action": "leave"},
        lambda b, a: a.actors["hero"].party_member_ids == [],
    ),
    "module_installed": (
        {"type": "module_installed", "actor_id": "hero", "base_id": "sword", "module_id": "shard"},
        lambda b, a: "shard" in a.things["sword"].installed_module_ids,
    ),
    "module_removed": (
        {
            "type": "module_removed",
            "actor_id": "hero",
            "base_id": "sword",
            "module_id": "ember-crystal",
        },
        lambda b, a: a.things["sword"].installed_module_ids == [],
    ),
    "implant_installed": (
        {"type": "implant_installed", "actor_id": "hero", "item_id": "eye"},
        lambda b, a: a.actors["hero"].implants == {"ocular": ["eye"]},
    ),
    "implant_removed": (
        {"type": "implant_removed", "actor_id": "hero", "item_id": "eye"},
        lambda b, a: a.actors["hero"].implants == {},
    ),
    "spell_learned": (
        LEARN,
        lambda b, a: [sp.name for sp in a.actors["hero"].spells] == ["Spark", "Frost Touch"],
    ),
    "tracker": (
        {"type": "tracker", "action": "add", "name": "Flood", "kind": "countdown", "minutes": 90},
        lambda b, a: a.trackers["flood"].until == b.time.plus(90),
    ),
    "combat": (
        {"type": "combat", "state": "started"},
        lambda b, a: a.in_combat and not b.in_combat,
    ),
    "description": (
        {"type": "description", "target_id": "chest", "description": "Its lid is smashed."},
        lambda b, a: a.things["chest"].description == "Its lid is smashed.",
    ),
    "schedule_event": (
        {
            "type": "schedule_event",
            "event": "The gate opens.",
            "location_id": "square",
            "in_minutes": 30,
        },
        lambda b, a: (
            [
                (e.location_id, e.due.total_minutes, e.region_id)
                for e in a.scheduled_events.values()
                if e.event == "The gate opens."
            ]
            == [("square", b.time.total_minutes + 30, "village")]
        ),
    ),
    "vehicle_departs": (
        {
            "type": "vehicle_departs",
            "vehicle_id": "cart",
            "destination_id": "kitchen",
            "travel_minutes": 20,
        },
        lambda b, a: (
            a.locations["cart"].vehicle is not None
            and a.locations["cart"].vehicle.arrival == b.time.plus(20)
            and not any("cart" in (e.from_location_id, e.to_location_id) for e in a.exits.values())
        ),
    ),
    "danger_level": (
        {"type": "danger_level", "level": 4},
        lambda b, a: a.locations["square"].danger_level == 4,
    ),
    "hide": (
        {"type": "hide", "actor_id": "mira"},
        lambda b, a: a.rng != b.rng,  # the opposed check was rolled
    ),
    "mystery": (
        {"type": "mystery", "name": "The Ledger", "text": "The mayor forged it.", "thread": "Coin"},
        lambda b, a: (
            [t.name for t in a.mystery_threads.values() if t.status == "active"] == ["Coin"]
            and a.mystery_boxes["the-ledger"].text == "The mayor forged it."
        ),
    ),
    "player_moved": (
        {"type": "player_moved", "location_id": "kitchen", "companion_ids": ["mira"]},
        lambda b, a: (
            a.actors["hero"].location_id == "kitchen"
            and a.actors["hero"].previous_location_id == "square"
            and a.actors["mira"].location_id == "kitchen"
            and a.locations["kitchen"].visited
        ),
    ),
}

INVALID_REFERENCE: dict[str, dict[str, Any]] = {
    "item_used": {"type": "item_used", "thing_id": "ghost-item", "target_actor_id": "mira"},
    "defeated_enemy": {"type": "defeated_enemy", "actor_id": "ghost"},
    "condition": {"type": "condition", "actor_id": "ghost", "outcome": "incapacitated"},
    "new_skill": {"type": "new_skill", "name": "Fishing", "attribute": "ghost-attribute"},
    "item_appear": {"type": "item_appear", "name": "Map", "actor_id": "ghost"},
    "pick_up": {"type": "pick_up", "actor_id": "hero", "thing_id": "ghost-item"},
    "drop": {"type": "drop", "actor_id": "hero", "thing_id": "chest"},
    "transfer": {
        "type": "transfer",
        "from_actor_id": "hero",
        "to_actor_id": "ghost",
        "thing_id": "tea",
    },
    "consume": {"type": "consume", "thing_id": "ghost-item"},
    "damage": {"type": "damage", "actor_id": "ghost", "severity": "low"},
    "heal": {"type": "heal", "actor_id": "ghost", "magnitude": "small"},
    "status_gained": {"type": "status_gained", "actor_id": "ghost", "name": "Soaked"},
    "status_lost": {"type": "status_lost", "actor_id": "hero", "effect_id": "ghost-effect"},
    "need": {
        "type": "need",
        "actor_id": "hero",
        "bar_id": "ghost-bar",
        "direction": "increase",
        "magnitude": "small",
    },
    "npc_arrival": {"type": "npc_arrival", "actor_id": "ghost"},
    "npc_departure": {"type": "npc_departure", "actor_id": "mira", "location_id": "ghost-place"},
    "new_exit": {
        "type": "new_exit",
        "name": "Nowhere",
        "travel_minutes": 1,
        "to_location_id": "ghost-place",
    },
    "quest_received": {
        "type": "quest_received",
        "name": "Q",
        "giver_id": "ghost",
        "objectives": ["x"],
    },
    "objective_completed": {
        "type": "objective_completed",
        "quest_id": "broth",
        "objective_id": "ghost",
    },
    "description": {"type": "description", "target_id": "ghost-item", "description": "x"},
    "disposition": {
        "type": "disposition",
        "actor_id": "ghost",
        "kind": "trust",
        "direction": "decrease",
    },
    "hostile_to_friendly": {"type": "hostile_to_friendly", "actor_id": "ghost"},
    "relationship": {
        "type": "relationship",
        "actor_id": "mira",
        "target_id": "ghost",
        "label": "x",
    },
    "faction_reputation": {
        "type": "faction_reputation",
        "faction_id": "ghost-faction",
        "direction": "increase",
        "size": "small",
    },
    "party": {"type": "party", "actor_id": "ghost", "action": "join"},
    "module_installed": {
        "type": "module_installed",
        "actor_id": "hero",
        "base_id": "ghost-item",
        "module_id": "tea",
    },
    "module_removed": {
        "type": "module_removed",
        "actor_id": "hero",
        "base_id": "sword",
        "module_id": "ghost-item",
    },
    "implant_installed": {"type": "implant_installed", "actor_id": "ghost", "item_id": "eye"},
    "implant_removed": {"type": "implant_removed", "actor_id": "ghost", "item_id": "eye"},
    "spell_learned": LEARN | {"actor_id": "ghost"},
    "tracker": {"type": "tracker", "action": "update", "tracker_id": "ghost", "value": 1},
    "schedule_event": {
        "type": "schedule_event",
        "event": "x",
        "location_id": "ghost-place",
        "in_minutes": 5,
    },
    "vehicle_departs": {
        "type": "vehicle_departs",
        "vehicle_id": "ghost",
        "destination_id": "kitchen",
        "travel_minutes": 20,
    },
    "hide": {"type": "hide", "actor_id": "ghost"},
    "mystery": {"type": "mystery", "box_id": "ghost", "name": "Ghost", "text": "x"},
    "player_moved": {"type": "player_moved", "location_id": "ghost-place"},
}

BOUND_VIOLATION: dict[str, dict[str, Any]] = {
    "item_used": {"type": "item_used", "thing_id": "sword", "target_actor_id": "mira"},  # no effect
    "defeated_enemy": {"type": "defeated_enemy", "actor_id": "mira"},  # a party member
    "condition": {"type": "condition", "actor_id": "mira", "outcome": "dead"},  # already dead
    "new_skill": {"type": "new_skill", "name": "Stealth"},  # exists
    "item_appear": {"type": "item_appear", "name": "Coin", "quantity": 101},
    "pick_up": {"type": "pick_up", "actor_id": "hero", "thing_id": "chest", "quantity": 2},
    "drop": {"type": "drop", "actor_id": "hero", "thing_id": "tea", "quantity": 9},  # only 3
    "transfer": {
        "type": "transfer",
        "from_actor_id": "hero",
        "to_actor_id": "mira",
        "thing_id": "tea",
        "quantity": 4,
    },
    "consume": {"type": "consume", "thing_id": "tea", "quantity": 4},
    "status_gained": {
        "type": "status_gained",
        "actor_id": "hero",
        "name": "Curse",
        "minutes": 30 * 1440 + 1,
    },
    "need": {
        "type": "need",
        "actor_id": "mira",
        "bar_id": "food",
        "direction": "increase",
        "magnitude": "small",
    },
    "currency": {"type": "currency", "amount": -1},  # more than the player has
    "xp": {"type": "xp", "amount": 101},
    "npc_arrival": {"type": "npc_arrival", "actor_id": "hero"},  # the player is no NPC
    "npc_departure": {"type": "npc_departure", "actor_id": "mira", "location_id": "square"},
    "new_exit": {"type": "new_exit", "name": "Far Road", "travel_minutes": 7 * 1440 + 1},
    "time_passed": {"type": "time_passed", "minutes": 1441},
    "objective_completed": {
        "type": "objective_completed",
        "quest_id": "broth",
        "objective_id": "obj-1",
    },
    "description": {"type": "description", "target_id": "kitchen", "description": "x"},  # away
    "disposition": {  # only NPCs have dispositions here
        "type": "disposition",
        "actor_id": "hero",
        "kind": "trust",
        "direction": "decrease",
    },
    "hostile_to_friendly": {"type": "hostile_to_friendly", "actor_id": "mira"},  # not hostile
    "relationship": {"type": "relationship", "actor_id": "mira", "target_id": "hero", "label": "x"},
    "faction_reputation": {  # nobody of the guild saw it
        "type": "faction_reputation",
        "faction_id": "guild",
        "direction": "increase",
        "size": "small",
    },
    "party": {"type": "party", "actor_id": "mira", "action": "join"},  # already a member
    "module_installed": {  # already installed
        "type": "module_installed",
        "actor_id": "hero",
        "base_id": "sword",
        "module_id": "ember-crystal",
    },
    "module_removed": {  # not installed
        "type": "module_removed",
        "actor_id": "hero",
        "base_id": "sword",
        "module_id": "tea",
    },
    "implant_installed": {"type": "implant_installed", "actor_id": "hero", "item_id": "eye"},
    "implant_removed": {"type": "implant_removed", "actor_id": "hero", "item_id": "tea"},
    "spell_learned": LEARN | {"name": "Spark"},  # already known
    "tracker": {"type": "tracker", "action": "update", "tracker_id": "bowls", "value": 51},
    "quest_received": {
        "type": "quest_received",
        "name": "Q",
        "objectives": ["x"],
        "reward_xp": 1001,
    },
    "schedule_event": {
        "type": "schedule_event",
        "event": "x",
        "location_id": "square",
        "in_minutes": 30 * 1440 + 1,
    },
    "vehicle_departs": {
        "type": "vehicle_departs",
        "vehicle_id": "cart",
        "destination_id": "kitchen",
        "travel_minutes": 8 * 1440,
    },
    "hide": {"type": "hide", "actor_id": "hero"},  # the player does not hide from themselves
    "mystery": {"type": "mystery", "name": "One Too Many", "text": "x"},  # no thread left
    "player_moved": {"type": "player_moved", "location_id": "square"},
}

TYPE_ERRORS: dict[str, dict[str, Any]] = {
    "item_used": {"type": "item_used", "thing_id": 5, "target_actor_id": "mira"},
    "defeated_enemy": {"type": "defeated_enemy", "actor_id": None},
    "condition": {"type": "condition", "actor_id": "mira", "outcome": "tot"},
    "new_skill": {"type": "new_skill", "name": ""},
    "item_appear": {"type": "item_appear", "name": "Coin", "quantity": "1.000"},
    "pick_up": {"type": "pick_up", "actor_id": "Hero Name", "thing_id": "chest"},
    "drop": {"type": "drop", "actor_id": "hero", "thing_id": "tea", "quantity": "zwei"},
    "transfer": {
        "type": "transfer",
        "from_actor_id": "hero",
        "to_actor_id": "mira",
        "thing_id": "tea",
        "quantity": 1.5,
    },
    "consume": {"type": "consume", "thing_id": "tea", "quantity": 0},
    "damage": {"type": "damage", "actor_id": "hero", "severity": "mittel"},
    "heal": {"type": "heal", "actor_id": "hero", "magnitude": 10},
    "status_gained": {
        "type": "status_gained",
        "actor_id": "hero",
        "name": "Soaked",
        "minutes": "2 Stunden",
    },
    "status_lost": {"type": "status_lost", "actor_id": "hero"},
    "need": {
        "type": "need",
        "actor_id": "hero",
        "bar_id": "food",
        "direction": "up",
        "magnitude": "small",
    },
    "currency": {"type": "currency", "amount": "3,5"},
    "xp": {"type": "xp", "amount": 0},
    "npc_appear": {"type": "npc_appear", "name": ""},
    "npc_arrival": {"type": "npc_arrival", "actor_id": None},
    "npc_departure": {"type": "npc_departure", "actor_id": "mira", "location_id": 7},
    "new_exit": {"type": "new_exit", "name": "Road", "travel_minutes": "bis Mittag"},
    "time_passed": {"type": "time_passed", "minutes": -5},
    "quest_received": {"type": "quest_received", "name": "Q", "objectives": []},
    "objective_completed": {"type": "objective_completed", "quest_id": "broth", "objective_id": 1},
    "description": {"type": "description", "target_id": "chest"},
    "combat": {"type": "combat", "state": "begonnen"},
    "disposition": {
        "type": "disposition",
        "actor_id": "mira",
        "kind": "Freundschaft",
        "direction": "increase",
    },
    "hostile_to_friendly": {"type": "hostile_to_friendly", "actor_id": None},
    "relationship": {"type": "relationship", "actor_id": "mira", "target_id": "tom"},
    "faction_reputation": {
        "type": "faction_reputation",
        "faction_id": "hearth",
        "direction": "increase",
        "size": "mittel",
    },
    "party": {"type": "party", "actor_id": "mira", "action": "beitreten"},
    "module_installed": {"type": "module_installed", "actor_id": "hero", "module_id": "x"},
    "module_removed": {
        "type": "module_removed",
        "actor_id": "hero",
        "base_id": "sword",
        "module_id": 5,
    },
    "implant_installed": {"type": "implant_installed", "actor_id": "hero", "item_id": None},
    "implant_removed": {"type": "implant_removed", "actor_id": "hero"},
    "spell_learned": LEARN | {"mana_usage": "viel"},
    "tracker": {"type": "tracker", "action": "add", "name": "T", "kind": "Zähler"},
    "schedule_event": {
        "type": "schedule_event",
        "event": "x",
        "location_id": "square",
        "in_minutes": "eine Stunde",
    },
    "vehicle_departs": {
        "type": "vehicle_departs",
        "vehicle_id": "cart",
        "destination_id": "kitchen",
        "travel_minutes": "2 Stunden",
    },
    "danger_level": {"type": "danger_level", "level": "4"},
    "hide": {"type": "hide", "actor_id": "Mira Moss"},
    "mystery": {"type": "mystery", "name": "", "text": "x"},
    "player_moved": {"type": "player_moved", "location_id": "Die Küche"},
}


def with_cart(state: State | None = None) -> State:
    """A cart (a vehicle) docked at the square that can drive to the kitchen."""
    state = state or small_state()
    state.locations["cart"] = Location(
        id="cart",
        name="Cart",
        region_id="village",
        vehicle=VehicleInfo(
            destination_ids=["kitchen", "square"],
            current_destination_id="square",
            exit_id="cart-to-square",
        ),
    )
    for a, b in (("cart", "square"), ("square", "cart")):
        state.exits[f"{a}-to-{b}"] = Exit(
            id=f"{a}-to-{b}", from_location_id=a, to_location_id=b, name=b, travel_minutes=1
        )
    return state


def _with_mira_elsewhere() -> State:
    state = small_state()
    state.actors["mira"].location_id = "kitchen"
    return state


@pytest.mark.feature("FP-012")
@pytest.mark.parametrize("kind", VALID)
def test_valid_change_is_applied(kind: str) -> None:
    change, check = VALID[kind]
    state = _with_mira_elsewhere() if kind == "npc_arrival" else None
    if kind == "heal":
        state = small_state()
        state.actors["mira"].health = 1
    if kind == "defeated_enemy":
        state = small_state()
        state.actors["hero"].party_member_ids = []
    if kind == "module_installed":
        state = small_state()
        state.things["shard"] = Thing(id="shard", name="Shard", module_type="crystal")
        state.actors["hero"].inventory["shard"] = 1
    if kind == "implant_installed":
        state = small_state()
        state.actors["hero"].implants = {}
    if kind == "hostile_to_friendly":
        state = small_state()
        state.actors["mira"].is_hostile = True
    if kind == "vehicle_departs":
        state = with_cart()
    if kind == "relationship":
        state = small_state()
        state.actors["tom"] = state.actors["mira"].model_copy(
            update={"id": "tom", "name": "Tom", "dispositions": {}, "relationships": {}}
        )
    before, result = run(change, state=state)
    assert result.rejected == [] and len(result.applied) == 1
    assert check(before, result.state)
    assert before == (state or small_state())  # the input state is never mutated


@pytest.mark.feature("TI-03")
@pytest.mark.parametrize("kind", INVALID_REFERENCE)
def test_invalid_reference_is_rejected_without_change(kind: str) -> None:
    before, result = run(INVALID_REFERENCE[kind])
    assert result.applied == [] and len(result.rejected) == 1
    assert result.state == before
    assert result.rejected[0].code in {"unknown_reference", "unknown_need_bar", "not_present"}


@pytest.mark.feature("TI-03")
@pytest.mark.parametrize("kind", BOUND_VIOLATION)
def test_bound_violation_is_rejected_without_change(kind: str) -> None:
    state = small_state()
    state.quests["broth"].objectives[0].completed = True  # completing it again is an error
    if kind == "condition":
        state.actors["mira"].is_dead = True
    if kind == "vehicle_departs":
        state = with_cart(state)
    if kind == "mystery":  # three active threads: the rules allow no fourth
        for name in ("A", "B", "C"):
            run_state = apply_changes(
                state,
                [CHANGE.validate_python({"type": "mystery", "name": name, "text": "x"})],
                RULES,
            ).state
            state = run_state
    before, result = run(BOUND_VIOLATION[kind], state=state)
    assert result.applied == [] and len(result.rejected) == 1, result.applied
    assert result.state == before


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize("kind", TYPE_ERRORS)
def test_type_errors_and_localized_values_fail_the_schema(kind: str) -> None:
    with pytest.raises(ValidationError):
        ChangeList.model_validate_json(json.dumps({"changes": [TYPE_ERRORS[kind]]}), strict=True)


def test_every_change_type_has_all_four_cases() -> None:
    types = {m.model_fields["type"].annotation.__args__[0] for m in _types()}
    assert set(VALID) == types
    assert set(TYPE_ERRORS) == types
    # Changes without a reference or without a bound of their own:
    assert types - set(INVALID_REFERENCE) == {
        "currency",
        "xp",
        "npc_appear",
        "time_passed",
        "combat",
        "danger_level",
    }
    assert types - set(BOUND_VIOLATION) == {
        "damage",
        "heal",
        "status_lost",
        "npc_appear",
        "combat",
        "danger_level",  # 1-5 is part of the schema
    }


def _types() -> list[Any]:
    from app.ai.schemas import changes

    return [
        v
        for v in vars(changes).values()
        if isinstance(v, type) and issubclass(v, changes._Change) and "type" in v.model_fields
    ]


@pytest.mark.feature("TI-03")
def test_a_turn_keeps_valid_changes_and_drops_invalid_ones_atomically() -> None:
    before, result = run(
        {"type": "currency", "amount": 10},
        {"type": "consume", "thing_id": "tea", "quantity": 9},  # rejected: only 3
        {"type": "currency", "amount": -4},
    )
    assert [a.change.type for a in result.applied] == ["currency", "currency"]
    assert result.rejected[0].code == "invalid_quantity"
    assert result.state.actors["hero"].currency == 6
    assert result.state.actors["hero"].inventory["tea"] == 3


@pytest.mark.feature("TI-03")
def test_new_entities_per_turn_are_capped() -> None:
    changes = [{"type": "item_appear", "name": f"Pebble {i}"} for i in range(11)]
    _, result = run(*changes)
    assert len(result.applied) == 10
    assert [r.code for r in result.rejected] == ["too_many_new_entities"]


@pytest.mark.feature("FP-063")
def test_exit_to_a_known_location_gets_its_reverse() -> None:
    _, result = run(
        {"type": "new_exit", "name": "Cellar", "travel_minutes": 4, "to_location_id": "cellar"}
    )
    pairs = {
        (e.from_location_id, e.to_location_id, e.travel_minutes)
        for e in result.state.exits.values()
    }
    assert {("square", "cellar", 4), ("cellar", "square", 4)} <= pairs


def test_partial_stack_moves_into_a_new_stack_with_its_own_thing() -> None:
    _, result = run(
        {
            "type": "transfer",
            "from_actor_id": "hero",
            "to_actor_id": "mira",
            "thing_id": "tea",
            "quantity": 1,
        }
    )
    state = result.state
    assert state.actors["hero"].inventory["tea"] == 2 and state.actors["mira"].inventory == {
        "tea-2": 1
    }
    assert state.things["tea-2"].name == "Tea"


def _enemy_state() -> State:
    state = small_state()
    state.actors["hero"].party_member_ids = []
    state.actors["mira"].level = 3
    state.actors["hero"].level = 4
    return state


@pytest.mark.feature("FP-035")
def test_defeat_xp_is_scaled_once_and_replaces_accomplishment_xp() -> None:
    """BUG-03: legacy divided by the player level twice. Here: max(25, 50 * 3) = 150, scaled
    once by level 4 (/2) = 75, uncapped (the rules computed it, not the AI)."""
    _, result = run(
        {"type": "xp", "amount": 20},
        {"type": "defeated_enemy", "actor_id": "mira"},
        {"type": "defeated_enemy", "actor_id": "mira"},
        state=_enemy_state(),
    )
    assert result.state.actors["hero"].experience == 75
    assert [r.code for r in result.rejected] == ["superseded_by_defeat", "duplicate"]


def test_an_exact_repeat_in_one_batch_is_rejected_but_a_different_one_applies() -> None:
    """The model sometimes lists a change twice; the summary showed it twice and it hit twice."""
    hurt = {"type": "damage", "actor_id": "hero", "severity": "low", "reason": "a thorn"}
    _, result = run(hurt, hurt, {**hurt, "reason": "a fall"})
    assert [a.change.reason for a in result.applied] == ["a thorn", "a fall"]
    assert [r.code for r in result.rejected] == ["duplicate"]


@pytest.mark.feature("FP-037")
def test_a_corpse_leaves_the_scene_after_five_committed_turns() -> None:
    from app.domain.commands import CountDownCorpses, apply

    state = _enemy_state()
    state.actors["mira"].inventory = {"tea": 3}
    state.actors["hero"].inventory.pop("tea")
    state = run({"type": "condition", "actor_id": "mira", "outcome": "dead"}, state=state)[1].state
    assert state.locations["square"].things["tea"] == 3  # dropped where she fell
    for turn in range(1, 6):
        assert state.actors["mira"].location_id == "square", turn
        apply(state, CountDownCorpses(), RULES)
    assert state.actors["mira"].location_id is None
    assert state.actors["mira"].previous_location_id == "square"


@pytest.mark.feature("FP-037")
def test_whoever_drops_to_zero_health_dies_by_rule_not_by_the_model() -> None:
    state = _enemy_state()
    state.actors["mira"].health = 1
    state.actors["mira"].inventory = {"tea": 3}
    state.actors["hero"].inventory.pop("tea")
    _, result = run(
        {"type": "damage", "actor_id": "mira", "severity": "low"},
        {"type": "condition", "actor_id": "mira", "outcome": "dead"},  # the model says it too
        state=state,
    )
    mira = result.state.actors["mira"]
    assert mira.is_dead and mira.corpse_countdown == 5 and mira.inventory == {}
    assert result.state.locations["square"].things["tea"] == 3
    assert [r.code for r in result.rejected] == ["actor_dead"]


@pytest.mark.feature("FP-037")
def test_a_poison_tick_to_zero_health_kills_and_a_knockout_does_not() -> None:
    from app.domain.characters.status_effects import NeedBarDelta, StatusEffect

    state = _enemy_state()
    poison = StatusEffect(
        id="poison",
        name="Poison",
        description="Burns.",
        need_bars=[NeedBarDelta(bar="health", delta=-1)],
    )
    state.actors["mira"].health, state.actors["mira"].status_effects = 2, [poison]
    _, result = run(
        {"type": "condition", "actor_id": "hero", "outcome": "incapacitated"},
        {"type": "time_passed", "minutes": 5},
        state=state,
    )
    assert result.state.actors["mira"].is_dead
    hero = result.state.actors["hero"]
    assert hero.is_incapacitated and not hero.is_dead and hero.health > 0


@pytest.mark.feature("FP-038")
def test_using_an_item_again_refreshes_its_effect() -> None:
    state = small_state()
    hero = state.actors["hero"]  # a copy: the fixture shares one effect object with the tea
    hero.status_effects = [hero.status_effects[0].model_copy(update={"remaining_minutes": 5})]
    _, result = run(
        {"type": "item_used", "thing_id": "tea", "target_actor_id": "hero"}, state=state
    )
    assert [e.remaining_minutes for e in result.state.actors["hero"].status_effects] == [30]
    assert result.state.actors["hero"].inventory["tea"] == 3  # using is not consuming


def test_an_applied_effect_does_not_share_state_with_the_item() -> None:
    from app.domain.commands import AdvanceTime, apply

    state = small_state()
    state.actors["hero"].status_effects = []
    state = run({"type": "item_used", "thing_id": "tea", "target_actor_id": "hero"}, state=state)[
        1
    ].state
    apply(state, AdvanceTime(minutes=10), RULES)
    assert state.actors["hero"].status_effects[0].remaining_minutes == 20
    assert state.things["tea"].effects_on_target[0].remaining_minutes == 30


@pytest.mark.feature("FP-012")
@pytest.mark.parametrize(
    "change",
    [
        {"type": "transfer", "from_actor_id": "hero", "to_actor_id": "mira", "thing_id": "sword"},
        {"type": "drop", "actor_id": "hero", "thing_id": "sword"},
    ],
)
def test_taking_an_equipped_item_unequips_it(change: dict[str, Any]) -> None:
    # robbed or disarmed in the story: the item really leaves the hand
    before, result = run(change)
    assert result.rejected == [] and len(result.applied) == 1
    hero = result.state.actors["hero"]
    assert "sword" not in hero.inventory and "sword" not in hero.gear.values()
    assert "sword" in before.actors["hero"].gear.values()


@pytest.mark.feature("FP-012")
def test_the_player_is_not_moved_from_a_scene_elsewhere() -> None:
    state = small_state()
    change = CHANGE.validate_python({"type": "player_moved", "location_id": "square"})
    result = apply_changes(state, [change], RULES, at="kitchen")  # an offscreen scene
    assert result.applied == [] and result.rejected[0].code == "not_present"


@pytest.mark.feature("FP-012")
def test_a_companion_must_be_in_the_scene() -> None:
    _, result = run({"type": "player_moved", "location_id": "kitchen", "companion_ids": ["ghost"]})
    assert result.applied == [] and result.rejected[0].code in {"unknown_reference", "not_present"}


@pytest.mark.feature("FP-089")
def test_a_new_character_never_takes_a_name_already_in_use() -> None:
    """Events and offscreen turns have no repair prompt: the shared validation rejects a
    name a character already has (case and spacing ignored), even within the same batch."""
    _, result = run(
        {"type": "npc_appear", "name": "Tobin"},
        {"type": "npc_appear", "name": " tobin", "description": "Another boy."},
    )
    assert [a.change.name for a in result.applied] == ["Tobin"]
    assert [r.code for r in result.rejected] == ["duplicate"]
    _, again = run({"type": "npc_appear", "name": "TOBIN"}, state=result.state)
    assert [r.code for r in again.rejected] == ["duplicate"]
    assert again.state == result.state
