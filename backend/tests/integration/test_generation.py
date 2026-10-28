"""World generation with FakeGateway (FP-060, FP-061, FP-062, FP-080, FP-089, NF-13)."""

import pytest

from app.ai.fake import FakeGateway
from app.ai.gateway import AIInvalidOutput, AIUnavailable
from app.ai.proposals import apply_all
from app.application.generation_service import GenerationService
from app.domain.characters.spec import CharacterSpec
from app.domain.commands import AdvanceTime, DepartVehicle
from app.domain.content import start_profiles
from app.domain.errors import RuleViolation
from app.domain.items.rarity import max_attribute_bonus
from app.domain.new_game import skeleton
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState, invariant_violations
from tests import scripts

pytestmark = pytest.mark.anyio


def _skeleton(seed: int = 7) -> GameState:
    start = start_profiles()["frontier-fantasy"]
    spec = CharacterSpec(name="Ash", class_name="Ranger")
    return skeleton(start, spec, language=None, seed=seed, rules=CampaignRules())


async def _world(seed: int = 7) -> GameState:
    fake = FakeGateway({"generation": scripts.new_game_script()})
    state = await GenerationService(fake).new_world(_skeleton(seed))
    fake.assert_consumed()
    return state


@pytest.mark.feature("FP-061")
async def test_new_world_builds_a_consistent_region_from_one_plan() -> None:
    state = await _world()
    assert invariant_violations(state) == []
    region = state.regions["millbrook-hamlet"]
    green = state.locations[region.entrance_location_id or ""]
    assert green.name == "Village Green" and not green.is_stub
    assert state.locations["old-mill"].is_stub and state.locations["river-dock"].is_stub
    pairs = {(e.from_location_id, e.to_location_id) for e in state.exits.values()}
    assert {("village-green", "old-mill"), ("old-mill", "village-green")} <= pairs
    stub = state.region_stubs["thornwood"]
    assert state.locations[stub.entrance_stub_id].region_id == "thornwood"
    assert {"walking-staff", "bread-loaf"} <= state.actors["player"].inventory.keys()


@pytest.mark.feature("FP-060")
async def test_stub_expansion_creates_npcs_and_things_with_the_location() -> None:
    state = await _world()
    npcs = [a for a in state.actors.values() if a.location_id == "village-green"]
    assert {a.name for a in npcs} == {"Hedda Brook", "Old Tam"}
    hedda = state.actors["hedda-brook"]
    assert hedda.faction_id == "valley-wardens" and 15 <= hedda.attributes["wisdom"] <= 17
    assert hedda.important_memories == [
        "Hedda Brook grew up by the river.",
        "The last winter was hard.",
    ]
    assert state.locations["village-green"].things.keys() == {"rain-barrel", "apple"}


@pytest.mark.feature("NF-13")
async def test_generation_is_deterministic_per_seed() -> None:
    assert await _world(seed=3) == await _world(seed=3)


@pytest.mark.feature("FP-080")
async def test_rarity_is_rolled_with_the_campaign_rng() -> None:
    state = await _world(seed=3)
    rarities = {t.id: t.rarity for t in state.things.values()}
    assert rarities["rain-barrel"] is None  # scenery has none
    assert rarities["apple"] and rarities["walking-staff"]
    assert state.rng != _skeleton(seed=3).rng  # the stored RNG advanced


@pytest.mark.feature("FP-080")
async def test_raw_bonuses_of_gear_are_scaled_by_the_rolled_rarity_and_level() -> None:
    kit = scripts.START_KIT | {
        "player_items": [
            scripts.START_KIT["player_items"][0] | {"attribute_bonuses": {"strength": 4}},
            scripts.START_KIT["player_items"][1] | {"attribute_bonuses": {"wisdom": 2}},
        ]
    }
    answers = scripts.new_game_script()
    answers[1] = scripts.dumps(kit)
    fake = FakeGateway({"generation": answers})
    state = await GenerationService(fake).new_world(_skeleton(seed=3))
    staff, bread = state.things["walking-staff"], state.things["bread-loaf"]
    top = max_attribute_bonus(staff.rarity, staff.level)
    assert staff.attribute_bonuses == {"strength": top}
    assert bread.attribute_bonuses == {}  # no gear slot, no bonus (legacy prompt rule)


@pytest.mark.feature("FP-080")
async def test_a_kit_bonus_for_an_unknown_attribute_goes_back_to_the_model() -> None:
    """S51 smoke: an unknown attribute was only refused while applying, so the new game failed
    without a repair."""
    kit = scripts.START_KIT | {
        "player_items": [scripts.START_KIT["player_items"][0] | {"attribute_bonuses": {"charm": 1}}]
    }
    answers = scripts.new_game_script()
    answers[1:1] = [scripts.dumps(kit)]
    fake = FakeGateway({"generation": answers})
    state = await GenerationService(fake).new_world(_skeleton())
    fake.assert_consumed()
    assert "unknown attributes ['charm']" in fake.requests[2].messages[-1].content
    assert "walking-staff" in state.actors["player"].inventory


@pytest.mark.feature("FP-080")
async def test_a_bonus_for_an_unknown_attribute_in_a_place_goes_back_to_the_model() -> None:
    state = await _world()
    bad = scripts.details("Mill Keeper")
    bad["things"][0] |= {"kind": "item", "gear_slot": "hands", "attribute_bonuses": {"agility": 1}}
    charm = {"name": "Charm", "description": "A charm.", "gear_slot": "neck"}
    bad["npcs"][0]["items"] = [charm | {"attribute_bonuses": {"perception": 2}}]
    fake = FakeGateway(
        {"generation": [scripts.dumps(bad), scripts.dumps(scripts.details("Mill Keeper"))]}
    )
    expanded = await GenerationService(fake).expand(state, "old-mill")
    repair = fake.requests[1].messages[-1].content
    assert (
        "unknown attributes ['agility']" in repair and "unknown attributes ['perception']" in repair
    )
    assert "mill-keeper" in expanded.actors


@pytest.mark.feature("FP-062")
async def test_a_stub_is_expanded_exactly_once() -> None:
    state = await _world()
    fake = FakeGateway({"generation": [scripts.dumps(scripts.details("Mill Keeper"))]})
    service = GenerationService(fake)
    expanded = await service.expand(state, "old-mill")
    assert not expanded.locations["old-mill"].is_stub
    assert ("old-mill", "village-green") in {
        (e.from_location_id, e.to_location_id) for e in expanded.exits.values()
    }
    assert await service.expand(expanded, "old-mill") is expanded  # no second AI call
    fake.assert_consumed()


@pytest.mark.feature("FP-062")
async def test_an_ai_failure_keeps_the_stub() -> None:
    state = await _world()
    before = state.model_copy(deep=True)
    fake = FakeGateway({"generation": [AIUnavailable("fake")]})
    with pytest.raises(AIUnavailable):
        await GenerationService(fake).expand(state, "old-mill")
    assert state == before and state.locations["old-mill"].is_stub


@pytest.mark.feature("FP-062")
async def test_a_region_entry_stub_becomes_a_region_with_the_stubs_id() -> None:
    state = await _world()
    entrance = state.region_stubs["thornwood"].entrance_stub_id
    fake = FakeGateway(
        {"generation": [scripts.dumps(scripts.REGION), scripts.dumps(scripts.details())]}
    )
    expanded = await GenerationService(fake).expand(state, entrance)
    assert "thornwood" in expanded.regions and "thornwood" not in expanded.region_stubs
    forest = expanded.locations[entrance]
    assert (forest.name, forest.region_id, forest.is_stub) == ("Forest Edge", "thornwood", False)
    assert expanded.locations["hunter-s-camp"].is_stub
    assert expanded.regions["thornwood"].entrance_location_id == entrance
    assert invariant_violations(expanded) == []


@pytest.mark.feature("FP-061")
async def test_a_region_exit_to_a_known_region_connects_instead_of_repeating_it() -> None:
    """Legacy `connectExistingRegion` (found by the B8 smoke: the model leads back to the
    region it came from): no new region and no repair call, but a way back to the place the
    region was entered from; a known region elsewhere is joined at its entrance."""
    state = await _world()
    entrance = state.region_stubs["thornwood"].entrance_stub_id
    plan = scripts.REGION | {
        "region_exits": [
            {
                "name": "Millbrook Hamlet",
                "description": "The hamlet by the river.",
                "relation": "adjacent",
                "from_location": "Hunter's Camp",
                "travel_minutes": 20,
            }
        ]
    }
    fake = FakeGateway({"generation": [scripts.dumps(plan), scripts.dumps(scripts.details())]})
    expanded = await GenerationService(fake).expand(state, entrance)
    fake.assert_consumed()  # accepted at once
    assert not [s for s in expanded.region_stubs.values() if s.name == "Millbrook Hamlet"]
    pairs = {(e.from_location_id, e.to_location_id) for e in expanded.exits.values()}
    assert {("hunter-s-camp", "river-dock"), ("river-dock", "hunter-s-camp")} <= pairs
    assert invariant_violations(expanded) == []


@pytest.mark.feature("FP-115")
async def test_harmless_extra_fields_in_a_plan_are_ignored_not_repaired() -> None:
    """B8 smoke: the model added a `description` to every planned location; that costs no
    repair call, the field is dropped. Missing or wrong fields are still repaired."""
    state = await _world()
    entrance = state.region_stubs["thornwood"].entrance_stub_id
    chatty = scripts.REGION | {
        "mood": "gloomy",
        "locations": [
            loc | {"description": f"Lots of words about {loc['name']}."}
            for loc in scripts.REGION["locations"]
        ],
    }
    fake = FakeGateway({"generation": [scripts.dumps(chatty), scripts.dumps(scripts.details())]})
    expanded = await GenerationService(fake).expand(state, entrance)
    fake.assert_consumed()  # no repair call
    assert expanded.locations[entrance].name == "Forest Edge"


@pytest.mark.feature("FP-089")
async def test_banned_and_duplicate_names_are_repaired_by_the_model() -> None:
    state = await _world()
    bad = scripts.details("Elara Vance", "Hedda Brook")  # banned word; name already used
    fake = FakeGateway(
        {"generation": [scripts.dumps(bad), scripts.dumps(scripts.details("Mill Keeper"))]}
    )
    expanded = await GenerationService(fake).expand(state, "old-mill")
    repair = fake.requests[1].messages[-1].content
    assert "banned word 'Elara'" in repair and "'Hedda Brook' is already used" in repair
    assert "mill-keeper" in expanded.actors


@pytest.mark.feature("FP-089")
async def test_names_that_stay_invalid_fail_the_generation() -> None:
    state = await _world()
    bad = scripts.dumps(scripts.details("Elara"))
    with pytest.raises(AIInvalidOutput):
        await GenerationService(FakeGateway({"generation": [bad] * 4})).expand(state, "old-mill")


@pytest.mark.feature("FP-047")
async def test_a_new_game_asks_in_small_parts_and_repairs_only_the_broken_one() -> None:
    """B8 smoke: one plan for everything was too much for a small model. Region and starting
    kit are separate answers; a broken kit is repaired alone, the region is not asked again."""
    extra = {"name": "Far Sight", "description": "Sees far.", "type": "Passive"}
    greedy = scripts.START_KIT | {
        "player_abilities": [*scripts.START_KIT["player_abilities"], extra]  # 4 for level 1
    }
    region, _, start = scripts.new_game_script()
    answers = [region, scripts.dumps(greedy), scripts.dumps(scripts.START_KIT), start]
    fake = FakeGateway({"generation": answers})
    state = await GenerationService(fake).new_world(_skeleton())
    fake.assert_consumed()
    asked = [r.messages[0].content for r in fake.requests]
    assert ["Create the starting region" in a for a in asked] == [True, False, False, False]
    assert "give at most 3 abilities in all" in fake.requests[2].messages[-1].content
    assert len(state.actors["player"].abilities) == 3 and "village-green" in state.locations


async def test_a_plan_with_an_unknown_exit_target_is_repaired() -> None:
    plan = dict(scripts.START_REGION)
    plan["locations"] = [scripts.location("Village Green", ("Nowhere", 5))]
    fake = FakeGateway({"generation": [scripts.dumps(plan), *scripts.new_game_script()]})
    state = await GenerationService(fake).new_world(_skeleton())
    assert "'Nowhere': not another planned location" in fake.requests[1].messages[-1].content
    assert "old-mill" in state.locations


@pytest.mark.feature("FP-043")
async def test_generated_npcs_carry_items_and_wear_their_gear() -> None:
    state = await _world()
    plan = scripts.details("Mill Keeper")
    plan["npcs"][0]["items"] = [
        {"name": "Leather Apron", "description": "Flour-dusted.", "gear_slot": "body"},
        {"name": "Iron Key", "description": "For the sluice gate."},
        {"name": "Work Gloves", "description": "Stiff canvas.", "gear_slot": "gloves"},
    ]
    fake = FakeGateway({"generation": [scripts.dumps(plan)]})
    expanded = await GenerationService(fake).expand(state, "old-mill")
    keeper = expanded.actors["mill-keeper"]
    assert keeper.inventory.keys() == {"leather-apron", "iron-key", "work-gloves"}
    assert keeper.gear == {"body": "leather-apron", "right-glove": "work-gloves"}
    assert invariant_violations(expanded) == []


async def test_generation_requests_use_the_generation_timeout() -> None:
    fake = FakeGateway({"generation": scripts.new_game_script()})
    await GenerationService(fake, timeout=600).new_world(_skeleton())
    assert {r.timeout for r in fake.requests} == {600}


@pytest.mark.feature("FP-071")
async def test_a_generated_region_brings_its_weather_and_rolls_the_first_one() -> None:
    state = await _world()
    region = state.regions["millbrook-hamlet"]
    assert [s.season for s in region.weather.seasons] == ["Winter", "Spring", "Summer", "Autumn"]
    assert (
        region.weather_state is not None and region.weather_state.season == "Spring"
    )  # profile start: April
    assert region.weather_state.name in {"Clear", "Rain"}


@pytest.mark.feature("FP-071")
async def test_weather_for_an_unknown_season_is_repaired() -> None:
    plan = dict(scripts.START_REGION)
    plan["weather"] = {
        "dynamic": True,
        "seasons": [
            {
                "season": "Monsoon",
                "weather_types": [
                    {
                        "name": "Rain",
                        "description": "Rain.",
                        "relative_frequency": 1,
                        "min_minutes": 90,
                        "max_minutes": 30,
                    },
                ],
            }
        ],
    }
    fake = FakeGateway({"generation": [scripts.dumps(plan), *scripts.new_game_script()]})
    await GenerationService(fake).new_world(_skeleton())
    repair = fake.requests[1].messages[-1].content
    assert "unknown season 'Monsoon'" in repair and "min_minutes is above max_minutes" in repair


@pytest.mark.feature("FP-018")
async def test_generated_regions_and_locations_bring_random_event_seeds() -> None:
    plan = dict(scripts.START_REGION)
    plan["random_events"] = ["A flock of geese crosses the road."]
    start = scripts.details("Hedda Brook")
    start["random_events"] = ["The mill wheel jams."]
    fake = FakeGateway(
        {
            "generation": [
                scripts.dumps(plan),
                scripts.dumps(scripts.START_KIT),
                scripts.dumps(start),
            ]
        }
    )
    state = await GenerationService(fake).new_world(_skeleton())
    assert state.regions["millbrook-hamlet"].random_events == ["A flock of geese crosses the road."]
    assert state.locations["village-green"].random_events == ["The mill wheel jams."]


@pytest.mark.feature("FP-068")
async def test_a_generated_region_brings_large_and_huge_vehicles_with_their_routes() -> None:
    """B8-08 (legacy region generator `<vehicles>`): a "large" vehicle is a location docked at
    the place it is listed with, a "huge" one a pending region whose entrance docks there.
    Destinations are planned places or the entrance of a planned neighbouring region; the dock
    joins a fixed route (legacy). An unknown destination is repaired."""
    ferry = {
        "name": "Ferry",
        "description": "A flat ferry on a rope.",
        "size": "large",
        "destinations": [{"location": "Old Mill"}, {"region": "Thornwood", "location": "x"}],
        "icon": "⛴️",
    }
    barge = {"name": "River Barge", "description": "A barge with a deckhouse.", "size": "huge"}
    places = list(scripts.START_REGION["locations"])
    good = scripts.START_REGION | {
        "locations": [*places[:2], places[2] | {"vehicles": [ferry, barge]}]
    }
    lost = ferry | {"destinations": [{"region": "Atlantis", "location": "Gate"}]}
    bad = good | {"locations": [*places[:2], places[2] | {"vehicles": [lost]}]}
    answers = [scripts.dumps(bad), scripts.dumps(good), *scripts.new_game_script()[1:]]
    fake = FakeGateway({"generation": answers})
    state = await GenerationService(fake).new_world(_skeleton())
    assert "'Atlantis'" in fake.requests[1].messages[-1].content
    assert invariant_violations(state) == []
    thornwood = state.region_stubs["thornwood"].entrance_stub_id
    info = state.locations["ferry"].vehicle
    assert info is not None and info.icon == "⛴️" and not info.whole_region
    assert info.current_destination_id == "river-dock"
    assert info.destination_ids == ["river-dock", "old-mill", thornwood]
    hull = state.region_stubs["river-barge"]
    deck = state.locations[hull.entrance_stub_id]
    assert deck.vehicle is not None and deck.vehicle.whole_region
    assert deck.vehicle.current_destination_id == "river-dock"
    for boat in ("ferry", deck.id):
        ways = {
            (e.from_location_id, e.to_location_id)
            for e in state.exits.values()
            if boat in (e.from_location_id, e.to_location_id)
        }
        assert ways == {(boat, "river-dock"), ("river-dock", boat)}
    rules = CampaignRules()
    trip = [DepartVehicle(vehicle_id="ferry", destination_id=thornwood, minutes=20)]
    moved = apply_all(state, [*trip, AdvanceTime(minutes=20)], rules)
    assert moved.locations["ferry"].vehicle.current_destination_id == thornwood  # type: ignore[union-attr]
    with pytest.raises(RuleViolation):  # not one of its destinations
        apply_all(
            moved,
            [DepartVehicle(vehicle_id="ferry", destination_id="village-green", minutes=5)],
            rules,
        )


@pytest.mark.feature("FP-182")
async def test_a_character_who_works_magic_starts_with_spells_not_magic_abilities() -> None:
    """Abilities are never spells: the starting kit puts a mage's powers into spells, which cost
    mana and have no level of their own; two spells of one name are repaired."""
    bolt = {
        "name": "Fire Bolt",
        "description": "A dart of flame from the fingertips.",
        "mana_usage": "low",
        "effect_summary": "Burns one target nearby.",
    }
    blink = bolt | {"name": "Blink", "mana_usage": "medium", "effect_summary": "A short jump."}
    twice = scripts.START_KIT | {"player_spells": [bolt, bolt]}
    magical = scripts.START_KIT | {"player_spells": [bolt, blink]}
    region, _, start = scripts.new_game_script()
    fake = FakeGateway(
        {"generation": [region, scripts.dumps(twice), scripts.dumps(magical), start]}
    )
    state = await GenerationService(fake).new_world(_skeleton())
    fake.assert_consumed()
    kit_prompt = fake.requests[1].messages[-1].content
    assert "Abilities are never spells" in kit_prompt and '"player_spells"' in kit_prompt
    assert "spell names must be unique" in fake.requests[2].messages[-1].content
    spells = state.actors["player"].spells
    assert [(s.id, s.name, s.mana_usage) for s in spells] == [
        ("fire-bolt", "Fire Bolt", "low"),
        ("blink", "Blink", "medium"),
    ]
    assert "level" not in spells[0].model_dump()
