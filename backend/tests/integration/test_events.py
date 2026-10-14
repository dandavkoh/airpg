"""Scheduled and random events (FP-072, FP-018, BUG-09) with the legacy scenarios TIME-4,
TIME-7 and EVENT-1..8 (`legacy/tests/followup_api_playtest/scenarios/{long-time,
random-scheduled-events}/`). The fixture: the bell rings at the square (+30 min, the player is
there); the kitchen event (+45 min) is offscreen."""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.ai.budget import Budget
from app.ai.fake import FakeGateway
from app.ai.proposals import apply_all
from app.application.world_events import WorldEvents, due_events
from app.domain.commands import AdvanceTime
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.story.random_events import Pool, RandomEventRules, file_seeds, pick
from app.domain.world.scheduled_events import EventStatus, ScheduledEvent
from app.persistence.repository import JsonCampaignRepository
from tests import scripts
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RULES = CampaignRules()
NOW = datetime(2026, 10, 13, tzinfo=UTC)


def resolution(happened: bool = True, prose: str = "", *changes: dict[str, Any], **kw: Any) -> str:
    summary = kw.get("summary", "It happened.")
    return scripts.dumps(
        {
            "happened": happened,
            "summary": summary if happened else "",
            "prose_for_player": prose,
            "changes": list(changes),
        }
    )


def _state() -> GameState:
    state = small_state()
    start = state.time
    state.scheduled_events["marker"] = ScheduledEvent(
        id="marker",
        event="Someone paints a stripe on the kitchen hearth.",
        location_id="kitchen",
        due=start.plus(45),
        created=start,
    )
    state.things["chest"].description = "A plain chest."
    return state


def _advance(state: GameState, minutes: int) -> GameState:
    return apply_all(state, [AdvanceTime(minutes=minutes)], RULES)


def _world(
    fake: FakeGateway, rules: CampaignRules = RULES, turn_id: str | None = None
) -> WorldEvents:
    return WorldEvents(fake, rules, lambda: NOW, turn_id=turn_id)


def _kinds(state: GameState) -> list[tuple[str | None, str]]:
    return [(h.kind, h.content) for h in state.history[1:]]  # the fixture has one entry


@pytest.mark.feature("FP-072")
async def test_time4_two_events_in_one_advance_resolve_in_due_order_and_never_replay() -> None:
    """TIME-4 / EVENT-3 / EVENT-4: the visible bell (+30) gets a hidden record and the prose,
    the offscreen kitchen event (+45) only the hidden record, and its change happens there."""
    state = _advance(_state(), 60)
    assert [e.id for e in due_events(state)] == ["bell", "marker"]
    stripe = {"type": "description", "target_id": "kitchen", "description": "A striped hearth."}
    fake = FakeGateway(
        {
            "scheduled_event": [
                resolution(True, "The bell booms over the square.", summary="The bell rang."),
                resolution(True, "ignored: nobody is there", stripe, summary="Stripe painted."),
            ]
        }
    )
    after, records = await _world(fake).resolve_due(state)
    assert [(r.event_id, r.outcome) for r in records] == [
        ("bell", "resolved"),
        ("marker", "resolved"),
    ]
    assert _kinds(after) == [
        ("scheduled-event", "The bell rang."),
        ("scheduled-event-prose", "The bell booms over the square."),
        ("scheduled-event", "Stripe painted."),
    ]
    assert after.locations["kitchen"].description == "A striped hearth."
    bell, marker = after.scheduled_events["bell"], after.scheduled_events["marker"]
    assert (bell.status, bell.resolved, bell.player_prose) == (
        EventStatus.RESOLVED,
        state.time,
        "The bell booms over the square.",
    )
    assert (marker.status, marker.player_prose) == (EventStatus.RESOLVED, "")
    prompts = [r.messages[0].content for r in fake.requests]
    assert "<playerPresent>true" in prompts[0] and '<location id="square"' in prompts[0]
    assert "<playerPresent>false" in prompts[1] and '<location id="kitchen"' in prompts[1]
    again, none = await _world(FakeGateway({})).resolve_due(_advance(after, 30))
    assert none == [] and again.history == after.history  # no replay, no AI call


@pytest.mark.feature("FP-072")
async def test_event6_an_event_that_no_longer_makes_sense_is_skipped_without_trace() -> None:
    state = _advance(_state(), 35)
    fake = FakeGateway({"scheduled_event": [resolution(False)]})
    after, records = await _world(fake).resolve_due(state)
    assert [(r.event_id, r.outcome) for r in records] == [("bell", "skipped")]
    assert after.scheduled_events["bell"].status is EventStatus.SKIPPED
    assert after.history == state.history
    assert after.model_dump(exclude={"scheduled_events"}) == state.model_dump(
        exclude={"scheduled_events"}
    )


@pytest.mark.feature("FP-072")
async def test_an_event_whose_location_is_gone_is_skipped_without_a_call() -> None:
    state = _state()
    state.scheduled_events["bell"].location_id = None
    after, records = await _world(FakeGateway({})).resolve_due(_advance(state, 35))
    assert records[0].outcome == "skipped"


@pytest.mark.feature("FP-072")
async def test_event7_rejected_changes_keep_the_event_pending_and_change_nothing() -> None:
    state = _advance(_state(), 35)
    bad = {"type": "description", "target_id": "ghost-thing", "description": "x"}
    ok = {"type": "item_appear", "name": "Bell Rope"}
    fake = FakeGateway({"scheduled_event": [resolution(True, "Rope falls.", ok, bad)] * 3})
    after, records = await _world(fake).resolve_due(state)
    assert records[0].outcome == "failed" and records[0].rejected[0].code == "unknown_reference"
    assert after.scheduled_events["bell"].status is EventStatus.PENDING
    assert after.scheduled_events["bell"].failures == 1
    assert after.history == state.history and "bell-rope" not in after.things  # all or nothing
    for _ in range(2):  # after max_event_failures it is given up
        after, records = await _world(fake).resolve_due(after)
    assert after.scheduled_events["bell"].status is EventStatus.SKIPPED


@pytest.mark.feature("FP-072")
async def test_event8_resolved_events_survive_save_and_reload_and_do_not_replay(
    tmp_path: Path,
) -> None:
    """EVENT-8 / TIME-7."""
    repo = JsonCampaignRepository(tmp_path)
    state = _advance(_state(), 60)
    fake = FakeGateway({"scheduled_event": [resolution(True, "Bong."), resolution(True)]})
    resolved, _ = await _world(fake).resolve_due(state)
    repo.create("c", "Events", resolved)
    _, loaded = repo.load("c")
    assert loaded.scheduled_events == resolved.scheduled_events
    later, records = await _world(FakeGateway({})).resolve_due(_advance(loaded, 120))
    assert records == [] and later.history == loaded.history


@pytest.mark.feature("FP-072")
async def test_only_a_few_due_events_per_advance_and_errors_postpone_the_rest() -> None:
    state = _advance(_state(), 60)
    rules = CampaignRules(max_event_resolutions=1)
    after, records = await _world(
        FakeGateway({"scheduled_event": [resolution()]}), rules
    ).resolve_due(state)
    assert [r.event_id for r in records] == ["bell"]
    assert after.scheduled_events["marker"].status is EventStatus.PENDING
    budget = Budget(max_calls_per_turn=0, background_enabled=False)
    postponed, records = await _world(FakeGateway({}, budget=budget), turn_id="t1").resolve_due(
        state
    )
    assert [(r.event_id, r.outcome) for r in records] == [("bell", "postponed")]
    assert postponed == state


@pytest.mark.feature("FP-072")
def test_scheduling_in_the_past_or_at_a_stub_is_rejected() -> None:
    from app.ai.proposals import apply_changes
    from app.ai.schemas.changes import ScheduleEvent
    from app.domain.world.time import GameTime

    state = _state()
    past = ScheduleEvent(type="schedule_event", event="x", location_id="square", at=GameTime())
    stub = ScheduleEvent(type="schedule_event", event="x", location_id="store-door", in_minutes=5)
    both = ScheduleEvent(
        type="schedule_event", event="x", location_id="square", in_minutes=5, at=GameTime()
    )
    result = apply_changes(state, [past, stub, both], RULES)
    assert [r.code for r in result.rejected] == ["not_in_future", "unknown_reference", "invalid"]


# --- random events (FP-018) ------------------------------------------------------------


def random_answer(prose: str = "A cart loses a wheel.", *changes: dict[str, Any]) -> str:
    return scripts.dumps({"prose": prose, "changes": list(changes)})


@pytest.mark.feature("FP-018")
def test_chances_follow_the_rules_with_the_seeded_rng() -> None:
    rules = RandomEventRules()
    rng = Rng.from_seed(5)
    draws = Counter(
        (s.pool if s else None)
        for s in (
            pick(rules, rng, location_seeds=["l"], region_seeds=["r"], has_party=False)
            for _ in range(20_000)
        )
    )
    for pool, chance in [(Pool.LOCATION, 0.05), (Pool.REGION, 0.05), (Pool.RARE, 0.01)]:
        assert abs(draws[pool] / 20_000 - chance) < 0.01
    assert abs(draws[None] / 20_000 - 0.84) < 0.015
    first = pick(rules, Rng.from_seed(9), location_seeds=["l"], region_seeds=[], has_party=True)
    again = pick(rules, Rng.from_seed(9), location_seeds=["l"], region_seeds=[], has_party=True)
    assert first == again  # reproducible per seed


@pytest.mark.feature("FP-018")
def test_bug09_a_region_without_seeds_does_not_block_the_global_pools() -> None:
    rules = RandomEventRules(location=0, region=0.5, rare=0, common=1.0)
    seed = pick(rules, Rng.from_seed(1), location_seeds=[], region_seeds=[], has_party=False)
    assert seed is not None and seed.pool is Pool.COMMON and seed.text in file_seeds()["common"]
    assert (
        pick(
            RandomEventRules(enabled=False),
            Rng.from_seed(1),
            location_seeds=["l"],
            region_seeds=["r"],
            has_party=False,
        )
        is None
    )


@pytest.mark.feature("FP-018")
async def test_event1_a_location_event_uses_up_its_seed_and_is_told_once() -> None:
    """EVENT-1 / EVENT-2 (location): a 100 % location roll consumes the one seed, adds one
    random-event entry, applies its changes and resolves no scheduled event early."""
    state = _state()
    state.locations["square"].random_events = ["A goat escapes from its pen."]
    rules = CampaignRules(random_events=RandomEventRules(location=1.0, region=0, rare=0, common=0))
    goat = {"type": "npc_appear", "name": "Runaway Goat"}
    fake = FakeGateway({"random_event": [random_answer("A goat bolts past.", goat)]})
    after, record = await _world(fake, rules).random_event(state)
    assert record is not None and record.seed == "A goat escapes from its pen."
    assert after.locations["square"].random_events == []
    assert _kinds(after) == [("random-event", "A goat bolts past.")]
    assert after.actors["runaway-goat"].location_id == "square"
    assert after.scheduled_events == state.scheduled_events
    assert (
        "<eventText>A goat escapes from its pen.</eventText>"
        in fake.requests[0].messages[0].content
    )
    again, none = await _world(FakeGateway({}), rules).random_event(after)
    assert none is None  # the one-entry pool cannot dispatch twice


@pytest.mark.feature("FP-018")
@pytest.mark.parametrize("pool", [Pool.REGION, Pool.PARTY])
async def test_event2_forced_region_and_party_events(pool: Pool) -> None:
    state = _state()
    state.locations["square"].random_events = ["Local seed."]
    state.regions["village"].random_events = ["A region seed."]
    fake = FakeGateway({"random_event": [random_answer()]})
    after, record = await _world(fake).random_event(state, force=pool)
    assert record is not None
    assert after.locations["square"].random_events == ["Local seed."]  # location pool kept
    if pool is Pool.REGION:
        assert record.seed == "A region seed." and after.regions["village"].random_events == []
    else:
        assert record.seed in file_seeds()["party"]  # mira is in the party and here


async def test_a_failed_random_event_call_changes_nothing_but_the_roll() -> None:
    state = _state()
    rules = CampaignRules(random_events=RandomEventRules(common=1.0))
    budget = Budget(max_calls_per_turn=0, background_enabled=False)
    after, record = await _world(FakeGateway({}, budget=budget), rules, "t").random_event(state)
    assert record is None
    assert after.model_dump(exclude={"rng"}) == state.model_dump(exclude={"rng"})
