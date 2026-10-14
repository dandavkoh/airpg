"""Dispositions, relationships, factions, party, aliases and memories (FP-040, FP-041,
FP-044, FP-045, FP-046, FP-054, FP-092) with the legacy scenarios REL-1..REL-8
(`legacy/tests/followup_api_playtest/scenarios/relationships-factions/`). The fixture: Mira
(Hearth) is with the player at the square, Tom (Guild) as well, the cook Cinder in the kitchen."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.ai.fake import FakeGateway
from app.ai.proposals import apply_changes, faction_problems
from app.ai.schemas.changes import AnyChange
from app.ai.schemas.generation import NewGamePlan
from app.application.memories import Memories, witnessed_at
from app.domain.characters.dispositions import (
    FIRST_IMPRESSION_MULTIPLIER,
    Direction,
    change,
    dispositions,
    hostile_toward,
    label,
)
from app.domain.combat import is_hostile
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState, actors_named
from app.domain.story.history import HistoryEntry, Role
from app.persistence.repository import JsonCampaignRepository
from tests import scripts
from tests.factories import small_state

RULES = CampaignRules()
CHANGE: TypeAdapter[AnyChange] = TypeAdapter(AnyChange)
NOW = datetime(2026, 10, 13, tzinfo=UTC)


def _state() -> GameState:
    state = small_state()
    mira = state.actors["mira"]
    mira.dispositions, mira.relationships = {}, {}
    for id, name, location, faction in [
        ("tom", "Tom", "square", "guild"),
        ("cinder", "Cinder", "kitchen", None),
    ]:
        state.actors[id] = mira.model_copy(
            update={"id": id, "name": name, "location_id": location, "faction_id": faction},
            deep=True,
        )
    return state


def _apply(state: GameState, *changes: dict[str, Any], at: str | None = None) -> Any:
    return apply_changes(state, [CHANGE.validate_python(c) for c in changes], RULES, at=at)


# --- dispositions (FP-040) ---------------------------------------------------------------


@pytest.mark.feature("FP-040")
def test_a_first_impression_counts_triple_then_steps_are_typical() -> None:
    state = _state()
    mira = state.actors["mira"]
    step = dispositions().typical_step
    assert change(mira, "hero", "trust", Direction.INCREASE) == (
        0,
        step * FIRST_IMPRESSION_MULTIPLIER,
    )
    assert change(mira, "hero", "platonic", Direction.DECREASE) == (0, -step)  # not the first
    mira.dispositions["hero"]["trust"] = 199
    assert change(mira, "hero", "trust", Direction.INCREASE) == (199, 200)  # range -200..200


@pytest.mark.feature("FP-040")
def test_threshold_labels_come_from_the_definitions() -> None:
    assert label("platonic", 0) == "neutral"
    assert label("platonic", 45).startswith("friend")
    assert label("platonic", -150).startswith("hated")


@pytest.mark.feature("FP-040")
def test_rel6_hostility_follows_the_platonic_threshold_and_back() -> None:
    """REL-6: at the configured threshold the NPC is hostile although its flag is false;
    back at neutral it is not. Combat and the prompt use the same classifier."""
    state = _state()
    mira = state.actors["mira"]
    threshold = dispositions().types["platonic"].hostile_threshold
    assert threshold == -31
    mira.dispositions["hero"] = {"platonic": threshold}
    assert not mira.is_hostile and hostile_toward(mira, "hero") and is_hostile(state, mira)
    mira.dispositions["hero"]["platonic"] = 0
    assert not is_hostile(state, mira)


@pytest.mark.feature("FP-040")
def test_hostile_to_friendly_lifts_negative_feelings_and_the_flag() -> None:
    state = _state()
    state.actors["tom"].is_hostile = True
    state.actors["tom"].dispositions = {"hero": {"trust": -60, "respect": 12}}
    after = _apply(state, {"type": "hostile_to_friendly", "actor_id": "tom"}).state
    tom = after.actors["tom"]
    assert not tom.is_hostile and tom.dispositions["hero"]["trust"] == 0
    assert tom.dispositions["hero"]["respect"] == 12


# --- relationships (FP-045) ----------------------------------------------------------------


@pytest.mark.feature("FP-045")
def test_rel1_rel2_relationships_are_directed_and_updates_leave_the_other_side() -> None:
    state = _state()
    rel1 = _apply(
        state,
        {"type": "relationship", "actor_id": "mira", "target_id": "tom", "label": "trusts him"},
    ).state
    assert rel1.actors["mira"].relationships == {"tom": "trusts him"}
    assert rel1.actors["tom"].relationships == {}  # no reverse edge
    rel2 = _apply(
        rel1,
        {"type": "relationship", "actor_id": "tom", "target_id": "mira", "label": "owes her"},
        {"type": "relationship", "actor_id": "mira", "target_id": "tom", "label": "doubts him"},
    ).state
    assert rel2.actors["mira"].relationships == {"tom": "doubts him"}
    assert rel2.actors["tom"].relationships == {"mira": "owes her"}


# --- faction reputation (FP-046) -----------------------------------------------------------


@pytest.mark.feature("FP-046")
def test_rel4_rel5_reputation_changes_only_when_the_faction_saw_it() -> None:
    state = _state()
    report = {
        "type": "faction_reputation",
        "faction_id": "guild",
        "direction": "increase",
        "size": "small",
    }
    witnessed = _apply(state, report)  # Tom of the Guild is here
    assert witnessed.rejected == []
    assert witnessed.state.actors["hero"].faction_standings["guild"] == 1
    state.actors["tom"].location_id = "kitchen"
    private = _apply(state, report)  # REL-5: nobody of the Guild around
    assert [r.code for r in private.rejected] == ["not_witnessed"]
    assert "guild" not in private.state.actors["hero"].faction_standings


@pytest.mark.feature("FP-046")
@pytest.mark.feature("FP-092")
def test_starting_factions_and_standings_are_checked_for_the_repair_prompt() -> None:
    state = _state()
    plan = NewGamePlan.model_validate(
        scripts.NEW_GAME
        | {
            "factions": [
                {"name": "Hearth", "short_description": "Taken."},
                {
                    "name": "Ferrymen",
                    "short_description": "River folk.",
                    "relations": [{"faction": "Nobody", "status": "rival"}],
                },
            ],
            "faction_standings": [
                {"faction": "Guild", "reputation": 30},
                {"faction": "Guild", "reputation": 0},
                {"faction": "Ghosts", "reputation": 0},
            ],
        }
    )
    assert faction_problems(state, plan, 1, RULES) == [
        "create at most 1 new factions",
        "faction name 'Hearth' is already used; choose a different name",
        "faction 'Ferrymen': unknown related faction 'Nobody'",
        "standing for 'Guild' must be within -80..20",
        "standing for 'Guild' given twice",
        "standing for unknown faction 'Ghosts'",
    ]


# --- party and aliases (FP-041, FP-054) ----------------------------------------------------


@pytest.mark.feature("FP-041")
def test_party_join_and_leave_through_proposals() -> None:
    state = _state()
    joined = _apply(state, {"type": "party", "actor_id": "tom", "action": "join"}).state
    assert joined.actors["hero"].party_member_ids == ["mira", "tom"]
    assert joined.actors["tom"].was_ever_in_party
    far = _apply(state, {"type": "party", "actor_id": "cinder", "action": "join"})
    assert [r.code for r in far.rejected] == ["not_present"]
    state.actors["tom"].is_hostile = True
    hostile = _apply(state, {"type": "party", "actor_id": "tom", "action": "join"})
    assert [r.code for r in hostile.rejected] == ["invalid_action"]


@pytest.mark.feature("FP-054")
def test_aliases_resolve_and_ambiguity_is_not_guessed() -> None:
    state = _state()
    state.actors["tom"].aliases = ["Tommy", "The Smith"]
    assert [a.id for a in actors_named(state, "tommy", "square")] == ["tom"]
    assert [a.id for a in actors_named(state, "smith", "square")] == ["tom"]  # "the" ignored
    assert actors_named(state, "Tommy", "kitchen") == []
    state.actors["mira"].aliases = ["Tommy"]
    assert len(actors_named(state, "Tommy", "square")) == 2  # the caller must not guess


# --- memories (FP-044) ---------------------------------------------------------------------


def _story(state: GameState, *texts: str, at: str = "square") -> None:
    for i, text in enumerate(texts):
        state.history.append(
            HistoryEntry(
                id=f"s-{i}", role=Role.ASSISTANT, kind="player-action", content=text, location_id=at
            )
        )


@pytest.mark.feature("FP-044")
@pytest.mark.feature("FP-040")
@pytest.mark.anyio
async def test_rel3_who_stays_behind_remembers_and_changes_its_mind_once() -> None:
    """REL-3: the player leaves; Tom (who stays) keeps one memory and one positive step
    toward the player; Mira travels along and is not asked."""
    state = _state()
    _story(state, "You carry Tom's crates to the cart.")
    assert witnessed_at(state, "square")[-1].content == "You carry Tom's crates to the cart."
    answer = {
        "actor_id": "tom",
        "memory": "The stranger carried my crates without being asked.",
        "dispositions": [{"kind": "platonic", "direction": "increase", "reason": "a favor"}],
    }
    stray = {"actor_id": "mira", "memory": "Not asked.", "dispositions": []}
    fake = FakeGateway(scripts.memories(answer, stray))
    after = await Memories(fake, RULES).on_leave(state, "square", staying=["mira"])
    tom = after.actors["tom"]
    assert tom.important_memories[-1] == "The stranger carried my crates without being asked."
    assert tom.dispositions["hero"] == {"platonic": dispositions().typical_step * 3}
    assert after.actors["mira"].important_memories == state.actors["mira"].important_memories
    prompt = fake.requests[0].messages[0].content
    assert "[tom] Tom" in prompt and "[mira] Mira:" not in prompt.split("Characters:")[1]


@pytest.mark.feature("FP-044")
@pytest.mark.anyio
async def test_nothing_witnessed_means_no_call_and_memories_are_capped() -> None:
    state = _state()
    assert await Memories(FakeGateway({}), RULES).on_leave(state, "kitchen", []) == state
    rules = CampaignRules(max_memories=2, party_memory_interval=1)
    _story(state, "A long day.")
    fake = FakeGateway(scripts.memories({"actor_id": "mira", "memory": "Third."}))
    state.actors["mira"].important_memories = ["First.", "Second."]
    after = await Memories(fake, rules).party_interval(state, turn_number=5)
    assert after.actors["mira"].important_memories == ["Second.", "Third."]


@pytest.mark.feature("FP-040")
@pytest.mark.feature("FP-045")
@pytest.mark.feature("FP-046")
def test_rel8_social_state_survives_save_and_reload(tmp_path: Path) -> None:
    state = _apply(
        _state(),
        {"type": "relationship", "actor_id": "mira", "target_id": "tom", "label": "trusts him"},
        {"type": "disposition", "actor_id": "tom", "kind": "trust", "direction": "decrease"},
        {
            "type": "faction_reputation",
            "faction_id": "guild",
            "direction": "decrease",
            "size": "large",
        },
    ).state
    state.actors["tom"].dispositions["hero"]["platonic"] = -40  # disposition-derived hostility
    repo = JsonCampaignRepository(tmp_path)
    repo.create("c", "Social", state)
    _, loaded = repo.load("c")
    assert loaded.actors == state.actors
    assert is_hostile(loaded, loaded.actors["tom"])
    assert loaded.actors["hero"].faction_standings["guild"] == -4
