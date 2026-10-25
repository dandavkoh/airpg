"""Quests complete (FP-090, BUG-13), quest checks (FP-091), housekeeping (FP-014) and
trackers (FP-053). The fixture's quest `broth` has one objective; Mira gave it."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.ai.fake import FakeGateway
from app.ai.proposals import apply_all, apply_changes
from app.ai.schemas.changes import AnyChange
from app.application.upkeep import Upkeep
from app.domain.characters.dispositions import FIRST_IMPRESSION_MULTIPLIER, dispositions
from app.domain.commands import AnswerQuestOffer, ClaimQuestReward
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.quests import disposition_reward_delta
from tests import scripts
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RULES = CampaignRules()
CHANGE: TypeAdapter[AnyChange] = TypeAdapter(AnyChange)
NOW = datetime(2026, 10, 14, tzinfo=UTC)

OFFER = {
    "type": "quest_received",
    "name": "Find the Cat",
    "giver_id": "mira",
    "objectives": ["Search the square", "Bring it home"],
    "secret_notes": "The cat is in the cellar.",
    "reward_currency": 7,
    "reward_xp": 120,
    "reward_items": ["Mira's Ladle"],
    "reward_reputation": [{"faction_id": "hearth", "amount": 3}],
    "reward_dispositions": [{"actor_id": "mira", "kind": "platonic", "intensity": 2}],
}


def _apply(state: GameState, *changes: dict[str, Any]) -> Any:
    return apply_changes(state, [CHANGE.validate_python(c) for c in changes], RULES)


def _accepted() -> GameState:
    state = _apply(small_state(), OFFER).state
    assert "find-the-cat" in state.quest_offers and "find-the-cat" not in state.quests
    return apply_all(state, [AnswerQuestOffer(quest_id="find-the-cat", accept=True)], RULES)


@pytest.mark.feature("FP-090")
def test_offers_wait_for_the_answer_and_declining_leaves_no_quest() -> None:
    state = _apply(small_state(), OFFER).state
    declined = apply_all(state, [AnswerQuestOffer(quest_id="find-the-cat", accept=False)], RULES)
    assert declined.quest_offers == {} and "find-the-cat" not in declined.quests
    accepted = _accepted()
    assert accepted.quests["find-the-cat"].secret_notes == "The cat is in the cellar."


@pytest.mark.feature("FP-090")
def test_rewards_are_given_exactly_once_on_completion() -> None:
    state = _accepted()
    hero = state.actors["hero"]
    currency, xp, standing = hero.currency, hero.experience, hero.faction_standings["hearth"]
    trust = state.actors["mira"].dispositions["hero"]
    first = _apply(
        state, {"type": "objective_completed", "quest_id": "find-the-cat", "objective_id": "o1"}
    ).state
    assert first.actors["hero"].currency == currency  # not complete yet
    done = _apply(
        first, {"type": "objective_completed", "quest_id": "find-the-cat", "objective_id": "o2"}
    ).state
    quest, hero = done.quests["find-the-cat"], done.actors["hero"]
    assert quest.completed and quest.reward_claimed
    assert hero.currency == currency + 7 and hero.experience > xp
    assert hero.faction_standings["hearth"] == standing + 3
    assert "mira-s-ladle" in hero.inventory
    step = dispositions().typical_step
    assert done.actors["mira"].dispositions["hero"] == trust | {"platonic": 2 * step}  # not first
    with pytest.raises(RuleViolation, match="no reward due"):
        apply_all(done, [ClaimQuestReward(quest_id="find-the-cat")], RULES)
    again = _apply(
        done, {"type": "objective_completed", "quest_id": "find-the-cat", "objective_id": "o2"}
    )
    assert [r.code for r in again.rejected] == ["already_completed"]
    assert again.state.actors["hero"].currency == hero.currency


@pytest.mark.feature("FP-090")
@pytest.mark.parametrize(
    ("intensity", "delta"), [(1, 4), (3, 12), (-2, -8), (5, 10), (8, 16), (-10, -50), (0, 0)]
)
def test_disposition_reward_delta_follows_legacy(intensity: int, delta: int) -> None:
    assert disposition_reward_delta(intensity, 4, 50) == delta


@pytest.mark.feature("FP-090")
def test_a_first_impression_reward_counts_triple() -> None:
    state = _accepted()
    state.actors["mira"].dispositions = {}
    for objective in ("o1", "o2"):
        state = _apply(
            state,
            {"type": "objective_completed", "quest_id": "find-the-cat", "objective_id": objective},
        ).state
    expected = 2 * dispositions().typical_step * FIRST_IMPRESSION_MULTIPLIER
    assert state.actors["mira"].dispositions["hero"]["platonic"] == expected


@pytest.mark.feature("BUG-13")
def test_bug13_quests_with_the_same_name_stay_apart() -> None:
    other_cat = OFFER | {
        "secret_notes": "The cat is on the roof."
    }  # an exact repeat is a duplicate
    state = _apply(small_state(), OFFER, other_cat).state
    assert set(state.quest_offers) == {"find-the-cat", "find-the-cat-2"}


@pytest.mark.feature("FP-090")
def test_offer_rewards_are_bounded_and_referenced() -> None:
    result = _apply(
        small_state(),
        OFFER | {"reward_xp": 5000},
        OFFER | {"reward_reputation": [{"faction_id": "ghost", "amount": 1}]},
        OFFER | {"reward_dispositions": [{"actor_id": "hero", "kind": "trust", "intensity": 1}]},
    )
    assert [r.code for r in result.rejected] == ["out_of_range", "unknown_reference", "not_an_npc"]


# --- trackers (FP-053) ---------------------------------------------------------------------


@pytest.mark.feature("FP-053")
def test_trackers_are_typed_per_kind() -> None:
    state = small_state()
    result = _apply(
        state,
        {
            "type": "tracker",
            "action": "add",
            "name": "Harvest",
            "kind": "progress",
            "value": 2,
            "total": 5,
        },
        {"type": "tracker", "action": "add", "name": "Mood", "kind": "text", "text": "Tense"},
        {"type": "tracker", "action": "add", "name": "Odd", "kind": "count", "text": "three"},
        {"type": "tracker", "action": "add", "name": "Fill", "kind": "percentage", "value": 120},
        {
            "type": "tracker",
            "action": "update",
            "tracker_id": "harvest",
            "value": 3,
            "note": "Barn done.",
        },
        {"type": "tracker", "action": "remove", "tracker_id": "bowls"},
    )
    assert [r.change.name for r in result.rejected if hasattr(r.change, "name")] == ["Odd", "Fill"]
    trackers = result.state.trackers
    assert (trackers["harvest"].value, trackers["harvest"].note) == (3, "Barn done.")
    assert trackers["mood"].text == "Tense" and "bowls" not in trackers


@pytest.mark.feature("FP-053")
def test_at_most_fifteen_trackers() -> None:
    state = small_state()
    changes = [
        {"type": "tracker", "action": "add", "name": f"T{i}", "kind": "count", "value": i}
        for i in range(20)
    ]
    result = _apply(state, *changes)
    assert len(result.state.trackers) == RULES.max_trackers
    assert {r.code for r in result.rejected} == {"too_many_trackers"}


# --- quest checks and housekeeping (FP-091, FP-014) ------------------------------------------


def _with_story(state: GameState) -> GameState:
    state.history.append(
        HistoryEntry(
            id="s-1",
            role=Role.ASSISTANT,
            kind="player-action",
            content="You find the cat and carry it home.",
            location_id="square",
        )
    )
    return state


@pytest.mark.feature("FP-091")
async def test_quest_checks_run_every_fifth_turn_and_complete_through_validation() -> None:
    state = _with_story(_accepted())
    answer = scripts.dumps(
        {"quests": [{"quest_id": "find-the-cat", "completed_objective_ids": ["o1", "o2", "o9"]}]}
    )
    fake = FakeGateway({"quest_check": [answer]})
    upkeep = Upkeep(fake, RULES, turn_id=None)
    same, skipped = await upkeep.quest_check(state, turn_number=4)
    assert skipped is None and same == state
    after, record = await upkeep.quest_check(state, turn_number=5)
    assert record is not None and after.quests["find-the-cat"].reward_claimed
    assert [r.code for r in record.rejected] == ["unknown_reference"]  # o9 does not exist
    assert "The cat is in the cellar." in fake.requests[0].messages[0].content


@pytest.mark.feature("FP-014")
async def test_housekeeping_offers_quests_keeps_trackers_and_relationships() -> None:
    state = _with_story(small_state())
    state.actors["tom"] = state.actors["mira"].model_copy(
        update={"id": "tom", "name": "Tom", "relationships": {}, "dispositions": {}}, deep=True
    )
    answer = scripts.dumps(
        {
            "changes": [
                OFFER,
                {
                    "type": "tracker",
                    "action": "add",
                    "name": "Cat Hunt",
                    "kind": "percentage",
                    "value": 50,
                    "hidden_from_player": True,
                },
                {
                    "type": "relationship",
                    "actor_id": "tom",
                    "target_id": "mira",
                    "label": "admires her",
                },
                {"type": "tracker", "action": "update", "tracker_id": "ghost", "value": 1},
            ]
        }
    )
    upkeep = Upkeep(FakeGateway({"housekeeping": [answer]}), RULES, turn_id=None)
    after, record = await upkeep.housekeeping(state, turn_number=8)
    assert record is not None and len(record.applied) == 3 and len(record.rejected) == 1
    assert "find-the-cat" in after.quest_offers and after.trackers["cat-hunt"].hidden_from_player
    assert after.actors["tom"].relationships == {"mira": "admires her"}


@pytest.mark.feature("FP-014")
async def test_upkeep_errors_skip_the_step() -> None:
    from app.ai.budget import Budget

    budget = Budget(max_calls_per_turn=0, background_enabled=False)
    upkeep = Upkeep(FakeGateway({}, budget=budget), RULES, turn_id="t")
    state = _with_story(small_state())
    assert await upkeep.housekeeping(state, 4) == (state, None)
