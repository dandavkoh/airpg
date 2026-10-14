"""Stacks, containers and crafting in four modes (FP-081, FP-082, FP-083). The fixture: the
hero holds tea x3, the equipped sword and an implant; at the square stand a workbench, a
herb bush and the locked chest (one coin pouch inside, an old map still planned)."""

from collections import Counter
from datetime import UTC, datetime
from typing import Any

import pytest

from app.ai.fake import FakeGateway
from app.application.crafting_service import CraftRequest, Items
from app.domain.commands import Holder
from app.domain.errors import RuleViolation
from app.domain.items.thing import Thing, ThingKind
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState, invariant_violations
from tests import scripts
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RULES = CampaignRules()
NOW = datetime(2026, 10, 13, tzinfo=UTC)


def _state() -> GameState:
    state = small_state()
    extra = [
        Thing(id="workbench", name="Workbench", kind=ThingKind.SCENERY, is_crafting_station=True),
        Thing(id="herb-bush", name="Herb Bush", kind=ThingKind.SCENERY, is_harvestable=True),
        Thing(id="old-lamp", name="Old Lamp", is_salvageable=True, level=3),
        Thing(id="rope", name="Rope"),
    ]
    for thing in extra:
        state.things[thing.id] = thing
    square = state.locations["square"]
    square.things |= {"workbench": 1, "herb-bush": 1}
    state.actors["hero"].inventory |= {"old-lamp": 1, "rope": 2}
    return state


def items(*answers: str, **purposes: list[str]) -> tuple[Items, FakeGateway]:
    fake = FakeGateway({"crafting": list(answers), **purposes})
    return Items(lambda: fake, RULES, lambda: NOW), fake


def check(kind: str = "plausible", difficulty: str = "easy", **kw: Any) -> str:
    body: dict[str, Any] = {"reason": "Workable.", "type": kind}
    if kind == "plausible":
        body["check"] = {
            "reason": "Handiwork.",
            "skill": "Crafting",
            "attribute": "dexterity",
            "difficulty": difficulty,
        } | kw
    return scripts.dumps(body)


def result(*created: dict[str, Any], consumed: tuple[str, ...] = (), minutes: int = 30) -> str:
    return scripts.dumps(
        {
            "consumed_ids": list(consumed),
            "created": list(created),
            "minutes": minutes,
            "prose": "You work steadily.",
        }
    )


# --- crafting (FP-083) ---------------------------------------------------------------------


@pytest.mark.feature("FP-083")
async def test_craft_consumes_inputs_creates_the_item_and_takes_time() -> None:
    state = _state()
    service, fake = items(
        check(difficulty="trivial"),
        result(
            {"name": "Rope Sling", "description": "A sling.", "rarity": "uncommon"},
            consumed=("rope",),
            minutes=45,
        ),
    )
    request = CraftRequest(station_id="workbench", input_ids=["rope"], intended_name="Rope Sling")
    after, outcome = await service.craft(state, request)
    assert outcome.plausible and outcome.degree is not None and outcome.degree.success
    assert outcome.consumed_ids == ["rope"] and outcome.created_ids == ["rope-sling"]
    hero = after.actors["hero"]
    assert hero.inventory["rope"] == 1 and hero.inventory["rope-sling"] == 1
    assert after.things["rope-sling"].rarity == "Uncommon"
    assert after.time.total_minutes == state.time.total_minutes + 45
    assert [h.kind for h in after.history[-2:]] == ["crafting-input", "crafting"]
    assert invariant_violations(after) == []
    assert "[rope] Rope" in fake.requests[0].messages[0].content
    fake.assert_consumed()


@pytest.mark.feature("FP-083")
async def test_crafted_scenery_stays_at_the_location() -> None:
    state = _state()
    service, _ = items(check(), result({"name": "Rope Bridge", "description": "Spans the ditch."}))
    request = CraftRequest(
        station_id="workbench", input_ids=["rope"], intended_kind=ThingKind.SCENERY
    )
    after, outcome = await service.craft(state, request)
    (created,) = outcome.created_ids
    assert (
        after.things[created].kind is ThingKind.SCENERY
        and created in after.locations["square"].things
    )


@pytest.mark.feature("FP-083")
async def test_salvage_uses_the_target_and_returns_components() -> None:
    service, _ = items(check(), result({"name": "Brass Wick Holder", "description": "Small part."}))
    after, outcome = await service.craft(
        _state(), CraftRequest(mode="salvage", target_id="old-lamp")
    )
    assert "old-lamp" not in after.things and outcome.consumed_ids == ["old-lamp"]
    assert after.things["brass-wick-holder"].level == 3  # from the salvaged thing


@pytest.mark.feature("FP-083")
async def test_harvest_keeps_the_source_and_remembers_the_yield() -> None:
    service, _ = items(
        check(), result({"name": "Sage Leaves", "description": "Fragrant.", "count": 5})
    )
    after, _ = await service.craft(_state(), CraftRequest(mode="harvest", target_id="herb-bush"))
    bush = after.things["herb-bush"]
    assert bush.last_harvested == after.time and bush.harvested_items == ["Sage Leaves"]
    assert after.actors["hero"].inventory["sage-leaves"] == 5


@pytest.mark.feature("FP-083")
async def test_process_needs_a_processing_station() -> None:
    with pytest.raises(RuleViolation, match="no process station"):
        await items()[0].craft(_state(), CraftRequest(mode="process", station_id="workbench"))


@pytest.mark.feature("FP-083")
async def test_an_implausible_attempt_changes_only_the_history() -> None:
    state = _state()
    service, _ = items(check("implausible"))
    after, outcome = await service.craft(
        state, CraftRequest(input_ids=["tea"], intended_name="Sword")
    )
    assert not outcome.plausible
    assert after.model_dump(exclude={"history"}) == state.model_dump(exclude={"history"})
    assert after.history[-1].kind == "plausibility"


@pytest.mark.feature("FP-083")
@pytest.mark.parametrize(
    ("request_", "code"),
    [
        (CraftRequest(input_ids=["sword"]), "equipped"),
        (CraftRequest(input_ids=["chest"]), "not_empty"),
        (CraftRequest(input_ids=["rope", "rope"]), "duplicate_id"),
        (CraftRequest(input_ids=["ghost"]), "unknown_reference"),
        (CraftRequest(mode="harvest", target_id="old-lamp"), "not_harvestable"),
        (CraftRequest(mode="salvage"), "target_required"),
    ],
)
async def test_invalid_selections_fail_before_any_ai_call(
    request_: CraftRequest, code: str
) -> None:
    with pytest.raises(RuleViolation) as caught:
        await items()[0].craft(_state(), request_)
    assert caught.value.code == code


@pytest.mark.feature("FP-083")
async def test_things_out_of_reach_cannot_be_used() -> None:
    state = _state()
    state.locations["kitchen"].things["rope"] = state.actors["hero"].inventory.pop("rope")
    with pytest.raises(RuleViolation, match="not within reach"):
        await items()[0].craft(state, CraftRequest(input_ids=["rope"]))


@pytest.mark.feature("FP-083")
async def test_a_result_that_consumes_unselected_things_is_repaired() -> None:
    service, fake = items(
        check(),
        result({"name": "Tea Bundle", "description": "Tied."}, consumed=("sword",)),
        result({"name": "Tea Bundle", "description": "Tied."}, consumed=("tea",)),
    )
    after, outcome = await service.craft(_state(), CraftRequest(input_ids=["tea", "rope"]))
    assert "'sword' is not a selected input" in fake.requests[2].messages[-1].content
    assert outcome.consumed_ids == ["tea"] and after.actors["hero"].inventory["tea"] == 2


# --- containers (FP-082) --------------------------------------------------------------------


def contents(*entries: tuple[str, int]) -> str:
    return scripts.dumps(
        {"things": [{"name": n, "count": c, "description": f"{n}."} for n, c in entries]}
    )


@pytest.mark.feature("FP-082")
async def test_a_locked_container_opens_on_success_and_generates_its_seeds_once() -> None:
    state = _state()
    open_check = scripts.dumps(
        {
            "reason": "A sturdy lock.",
            "type": "plausible",
            "check": {
                "reason": "Lock.",
                "skill": "Lockpicking",
                "attribute": "dexterity",
                "difficulty": "trivial",
            },
        }
    )
    service, fake = items(open_check, contents(("Old Map", 2)), contents(("Old map", 1)))
    after, opened = await service.open(state, "chest", "I pick the lock with a hairpin.")
    assert opened.opened and opened.roll is not None
    assert (
        "exactly these things with these counts: Old map x1"
        in fake.requests[2].messages[-1].content
    )
    chest = after.things["chest"]
    assert not chest.requires_check_to_open and chest.content_seeds == []
    assert chest.contents.keys() == {"coin-pouch", "old-map"}
    again, second = await items()[0].open(after, "chest", "")
    assert second.opened and second.content_ids == [] and again == after  # no AI call


@pytest.mark.feature("FP-082")
async def test_a_failed_open_check_keeps_the_container_locked() -> None:
    state = _state()
    state.rng = Rng.from_seed(3)
    hard = scripts.dumps(
        {
            "reason": "Rusted shut.",
            "type": "plausible",
            "check": {
                "reason": "Force.",
                "skill": None,
                "attribute": "strength",
                "difficulty": "legendary",
            },
        }
    )
    after, opened = await items(hard)[0].open(state, "chest", "I pull at the lid.")
    assert not opened.opened and after.things["chest"].requires_check_to_open


# --- stacks and moving things (FP-081) ------------------------------------------------------


def _totals(state: GameState) -> Counter[str]:
    total: Counter[str] = Counter()
    holders = [
        *(a.inventory for a in state.actors.values()),
        *(loc.things for loc in state.locations.values()),
        *(t.contents for t in state.things.values()),
    ]
    for held in holders:
        for thing_id, count in held.items():
            total[state.things[thing_id].name] += count
    return total


@pytest.mark.feature("FP-081")
def test_split_merge_give_drop_and_store_keep_every_count() -> None:
    service = items()[0]
    state = _state()
    state.things["chest"].requires_check_to_open = False
    before = _totals(state)
    state = service.split(state, "tea", 1)
    hero = state.actors["hero"]
    assert hero.inventory["tea"] == 2 and hero.inventory["tea-2"] == 1
    state = service.merge(state, "tea", ["tea-2"])
    assert state.actors["hero"].inventory["tea"] == 3 and "tea-2" not in state.things
    state = service.move(state, "tea", Holder(kind="actor", id="mira"), 1)  # give
    state = service.move(state, "rope", Holder(kind="location", id="square"), 2)  # drop
    state = service.move(state, "rope", Holder(kind="container", id="chest"), 1)  # store
    stored = state.things["chest"].contents
    assert [state.things[i].name for i in stored if i != "coin-pouch"] == ["Rope"]  # a new stack
    assert _totals(state) == before and invariant_violations(state) == []


@pytest.mark.feature("FP-081")
def test_property_random_stack_operations_conserve_quantities() -> None:
    """Seeded property test: whatever valid moves happen, totals per thing stay the same."""
    service = items()[0]
    rng = Rng.from_seed(17)
    state = _state()
    state.things["chest"].requires_check_to_open = False
    before = _totals(state)
    targets = [
        Holder(kind="actor", id="hero"),
        Holder(kind="actor", id="mira"),
        Holder(kind="location", id="square"),
        Holder(kind="container", id="chest"),
    ]
    for _ in range(200):
        movable = [i for i, t in state.things.items() if t.name in {"Tea", "Rope"}]
        thing_id = movable[rng.randint(0, len(movable) - 1)]
        try:
            target = targets[rng.randint(0, len(targets) - 1)]
            state = service.move(state, thing_id, target, rng.randint(1, 3))
        except RuleViolation:
            continue
        assert _totals(state) == before
    assert invariant_violations(state) == []


@pytest.mark.feature("FP-081")
@pytest.mark.parametrize(
    ("thing_id", "target", "code"),
    [
        ("tea", Holder(kind="actor", id="ghost"), "not_present"),
        ("tea", Holder(kind="location", id="kitchen"), "not_present"),
        ("tea", Holder(kind="container", id="chest"), "closed"),
        ("workbench", Holder(kind="actor", id="hero"), "invalid_holder"),
        ("sword", Holder(kind="actor", id="mira"), "item_equipped"),
    ],
)
def test_invalid_moves_change_nothing(thing_id: str, target: Holder, code: str) -> None:
    with pytest.raises(RuleViolation) as caught:
        items()[0].move(_state(), thing_id, target, 1)
    assert caught.value.code == code


@pytest.mark.feature("FP-081")
def test_different_things_and_places_do_not_merge() -> None:
    service = items()[0]
    state = service.split(_state(), "rope", 1)
    with pytest.raises(RuleViolation, match="not 'Tea'"):
        service.merge(state, "tea", ["rope"])
    state = service.move(state, "rope-2", Holder(kind="location", id="square"), 1)
    with pytest.raises(RuleViolation, match="same place"):
        service.merge(state, "rope", ["rope-2"])
