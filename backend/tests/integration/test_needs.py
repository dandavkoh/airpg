"""Need bars through the turn's change path (FP-039): legacy scenarios NEED-1..6 and NEED-8
(`legacy/tests/followup_api_playtest/scenarios/need-bars/`). NEED-7 does not exist."""

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from app.ai.context import game_state
from app.ai.proposals import apply_changes
from app.ai.schemas.changes import AnyChange
from app.domain.characters.needs import default_need_bars, init_need_bars, threshold
from app.domain.characters.status_effects import EffectModifier, NeedBarDelta, StatusEffect
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.persistence.repository import JsonCampaignRepository
from tests.factories import small_state

RULES = CampaignRules()
CHANGE: TypeAdapter[AnyChange] = TypeAdapter(AnyChange)
NEEDS = default_need_bars()
pytestmark = pytest.mark.feature("FP-039")


def _state() -> GameState:
    state = small_state()
    for a in state.actors.values():
        a.need_bars = {}
        a.status_effects = []
        init_need_bars(a, NEEDS)
    state.actors["mira"].was_ever_in_party = True
    return state


def _apply(state: GameState, *changes: dict[str, object]) -> GameState:
    parsed = [CHANGE.validate_python(c) for c in changes]
    result = apply_changes(state, parsed, RULES)
    assert result.rejected == [], result.rejected
    return result.state


def test_need1_one_strenuous_minute_hits_player_and_party_member() -> None:
    state = _state()
    for a in state.actors.values():
        a.need_bars["stamina"] = 500
    change = {"direction": "decrease", "magnitude": "small", "bar_id": "stamina"}
    after = _apply(
        state,
        {"type": "need", "actor_id": "hero"} | change,
        {"type": "need", "actor_id": "mira"} | change,
        {"type": "time_passed", "minutes": 1},
    )
    # global small decrease 100, then +50 per minute of passive recovery
    assert after.actors["hero"].need_bars["stamina"] == 450
    assert after.actors["mira"].need_bars["stamina"] == 450


def test_need2_recovery_never_exceeds_the_range() -> None:
    state = _state()
    state.actors["hero"].need_bars["rest"] = 950
    after = _apply(
        state,
        {
            "type": "need",
            "actor_id": "hero",
            "bar_id": "rest",
            "direction": "increase",
            "magnitude": "large",
        },
        {"type": "time_passed", "minutes": 1},
    )
    assert after.actors["hero"].need_bars["rest"] == pytest.approx(999.4)  # 1000, then -0.6


def test_need3_one_threshold_is_crossed_once_and_the_prompt_says_so() -> None:
    state = _state()
    state.actors["hero"].need_bars["rest"] = 405
    bar = NEEDS.bars["rest"]
    assert threshold(bar, 405).name == "Rested"
    after = _apply(
        state,
        {
            "type": "need",
            "actor_id": "hero",
            "bar_id": "rest",
            "direction": "decrease",
            "magnitude": "small",
        },
    )
    assert after.actors["hero"].need_bars["rest"] == 395
    assert threshold(bar, 395).name == "Weary"
    prompt = game_state(after)
    assert (
        prompt.count("[rest]") == 1
        and threshold(bar, 395).sentence.replace("%CHARACTER%", "Hero") in prompt
    )


def _meal() -> Thing:
    fed = StatusEffect(
        id="well-fed",
        name="Well fed",
        description="A warm meal.",
        attributes=[EffectModifier(target="constitution", amount=1)],
        need_bars=[NeedBarDelta(bar="stamina", delta=2)],
        remaining_minutes=10,
    )
    return Thing(id="stew", name="Stew", effects_on_target=[fed])


def test_need4_a_meal_changes_food_once_and_starts_its_timed_effect_once() -> None:
    state = _state()
    state.things["stew"] = _meal()
    state.actors["hero"].inventory["stew"] = 1
    state.actors["hero"].need_bars |= {"food": 500, "stamina": 100}
    after = _apply(
        state,
        {
            "type": "need",
            "actor_id": "hero",
            "bar_id": "food",
            "direction": "increase",
            "magnitude": "medium",
        },
        {"type": "item_used", "thing_id": "stew", "target_actor_id": "hero"},
        {"type": "consume", "thing_id": "stew"},
        {"type": "time_passed", "minutes": 1},
    )
    hero = after.actors["hero"]
    assert hero.need_bars["food"] == pytest.approx(500 + 250 - 0.7)
    assert [e.id for e in hero.status_effects] == ["well-fed"]
    assert hero.status_effects[0].remaining_minutes == 9
    assert hero.need_bars["stamina"] == 100 + 50 + 2  # passive + the effect's per-minute delta
    assert "stew" not in after.things


def test_need5_a_timed_effect_ticks_and_expires_exactly_once() -> None:
    state = _state()
    state.things["stew"] = _meal()
    state.actors["hero"].inventory["stew"] = 1
    state.actors["hero"].need_bars["stamina"] = 0
    state = _apply(state, {"type": "item_used", "thing_id": "stew", "target_actor_id": "hero"})
    state = _apply(state, {"type": "time_passed", "minutes": 9})
    assert state.actors["hero"].status_effects[0].remaining_minutes == 1
    state = _apply(state, {"type": "time_passed", "minutes": 5})
    hero = state.actors["hero"]
    assert hero.status_effects == []
    assert hero.need_bars["stamina"] == 14 * 50 + 10 * 2  # the effect ticked for 10 minutes only


def test_need6_only_applicable_bars_of_an_audience_change() -> None:
    state = _state()
    state.actors["hero"].party_member_ids = []  # mira is now outside the party
    state.actors["mira"].need_bars["mana"] = 500
    result = apply_changes(
        state,
        [
            CHANGE.validate_python(
                {
                    "type": "need",
                    "actor_id": "mira",
                    "bar_id": "food",
                    "direction": "decrease",
                    "magnitude": "small",
                }
            ),
            CHANGE.validate_python(
                {
                    "type": "need",
                    "actor_id": "mira",
                    "bar_id": "mana",
                    "direction": "decrease",
                    "magnitude": "small",
                }
            ),
        ],
        RULES,
    )
    assert [r.code for r in result.rejected] == ["unknown_need_bar"]  # NPCs have no food bar
    assert result.state.actors["mira"].need_bars["mana"] == 400


def test_need8_raw_values_and_timed_effects_survive_save_and_reload(tmp_path: Path) -> None:
    state = _state()
    state.things["stew"] = _meal()
    state.actors["hero"].inventory["stew"] = 1
    state.actors["hero"].need_bars |= {"food": 333.3, "rest": 712.5}
    state = _apply(
        state,
        {"type": "item_used", "thing_id": "stew", "target_actor_id": "hero"},
        {"type": "time_passed", "minutes": 4},
    )
    repo = JsonCampaignRepository(tmp_path)
    repo.create("needs", "Needs", state)
    _, loaded = repo.load("needs")
    assert loaded == state
    assert loaded.actors["hero"].status_effects[0].remaining_minutes == 6
    ticked = _apply(loaded, {"type": "time_passed", "minutes": 1})
    assert ticked.actors["hero"].need_bars["food"] == pytest.approx(333.3 - 5 * 0.7)
