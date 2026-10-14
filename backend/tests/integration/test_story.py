"""Lorebooks, mysteries and plot notes (FP-075, FP-093, FP-024) with the background budget."""

from pathlib import Path

import pytest

from app.ai.context import game_state, user_prompt
from app.ai.fake import FakeGateway
from app.ai.proposals import apply_all
from app.application.background_jobs import BackgroundJobs
from app.domain.commands import NoteMystery
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.lorebooks import Lorebook, LoreEntry, from_sillytavern, matching
from app.domain.story.mysteries import capacity_full
from tests import scripts
from tests.factories import small_state
from tests.integration.test_background import _service

pytestmark = pytest.mark.anyio
RULES = CampaignRules()


def book(*entries: LoreEntry, enabled: bool = True) -> Lorebook:
    return Lorebook(id="lore", name="Lore", enabled=enabled, entries=list(entries))


# --- lorebooks (FP-075) -----------------------------------------------------------------


@pytest.mark.feature("FP-075")
def test_keys_match_whole_words_only_and_case_as_configured() -> None:
    cat = LoreEntry(keys=["cat"], content="Cats are sacred.")
    exact = LoreEntry(keys=["Mira"], content="Mira was a soldier.", case_sensitive=True)
    found = matching([book(cat, exact)], "They concatenate strings; mira laughs.", 2000)
    assert found == []  # legacy matched "cat" in "concatenate"
    found = matching([book(cat, exact)], "A CAT watches Mira, the cat-lover.", 2000)
    assert [e.content for e in found] == ["Cats are sacred.", "Mira was a soldier."]


@pytest.mark.feature("FP-075")
def test_constants_priority_and_the_token_budget() -> None:
    always = LoreEntry(constant=True, content="x" * 400, priority=1)  # 100 tokens
    high = LoreEntry(keys=["mill"], content="y" * 800, priority=50)  # 200 tokens
    low = LoreEntry(keys=["mill"], content="z" * 40, priority=5)
    off = LoreEntry(keys=["mill"], content="off", enabled=False)
    found = matching([book(always, high, low, off)], "the mill", 250)
    assert [e.content[0] for e in found] == ["y", "z"]  # the constant no longer fits: the end
    assert [e.content[0] for e in matching([book(always, high, low)], "the mill", 2000)] == [
        "y",
        "z",
        "x",
    ]
    assert matching([book(always, enabled=False)], "anything", 2000) == []


@pytest.mark.feature("FP-075")
def test_sillytavern_exports_are_imported() -> None:
    raw = {
        "entries": {
            "0": {"uid": 7, "key": ["mill", "wheel"], "content": "The mill.", "order": 3},
            "1": {"key": "river, ford", "content": "The ford.", "disable": True},
            "2": {"key": [], "content": "Always.", "constant": True, "extra": {"x": 1}},
        }
    }
    imported = from_sillytavern("lore", "Valley", raw)
    assert [(e.uid, e.keys, e.enabled, e.insertion_order) for e in imported.entries] == [
        (7, ["mill", "wheel"], True, 3),
        (1, ["river", "ford"], False, 100),
        (2, [], True, 100),
    ]
    assert len(from_sillytavern("l", "List", {"entries": [{"content": "a"}]}).entries) == 1
    with pytest.raises(ValueError):
        from_sillytavern("l", "Bad", {"name": "no entries"})


@pytest.mark.feature("FP-075")
def test_matching_lore_reaches_the_prompt_of_the_scene() -> None:
    state = small_state()
    state.lorebooks = {"lore": book(LoreEntry(keys=["Mira"], content="Mira fled the war."))}
    assert "Mira fled the war." in user_prompt("question", state, question="Who?")
    state.actors["mira"].location_id = "kitchen"  # not here any more: no match
    assert "Mira fled the war." not in user_prompt("question", state, question="Who?")
    assert "Mira fled the war." in user_prompt(
        "intent",
        state,
        character_name="Hero",
        present=[],
        action="I ask about Mira.",
        currency="",
        skills=[],
    )


# --- mysteries (FP-093) -----------------------------------------------------------------


def _note(state: GameState, name: str, thread: str | None = None) -> GameState:
    return apply_all(
        state, [NoteMystery(name=name, text=f"{name} is a lie.", thread=thread)], RULES
    )


@pytest.mark.feature("FP-093")
def test_threads_and_open_boxes_stay_within_the_limits() -> None:
    state = small_state()
    for name in ("A", "B", "C"):
        state = _note(state, name)
    assert not capacity_full(state, 3, 3)
    for i in range(2):
        for name in ("A", "B", "C"):
            state = _note(state, f"{name}{i}", thread=name)
    assert capacity_full(state, 3, 3)
    for blocked in ("D", "A"):  # no fourth thread, no fourth open box
        with pytest.raises(RuleViolation):
            _note(state, f"{blocked}-more", thread=blocked if blocked == "A" else None)
    a_boxes = next(t for t in state.mystery_threads.values() if t.name == "A").box_ids
    for box_id in a_boxes:
        state = apply_all(state, [NoteMystery(box_id=box_id, name="x", resolved=True)], RULES)
    assert next(t for t in state.mystery_threads.values() if t.name == "A").status == "concluded"
    assert not capacity_full(state, 3, 3)
    assert "A is a lie." not in game_state(state) and "B is a lie." in game_state(state)


@pytest.mark.feature("FP-093")
async def test_the_cleanup_resolves_answered_mysteries_on_its_interval(tmp_path: Path) -> None:
    state = _note(_note(small_state(), "Ledger"), "Mask")
    fake = FakeGateway({"background": [scripts.dumps({"resolved": ["ledger", "ghost"]})]})
    service = _service(tmp_path, fake, state, CampaignRules(background_calls=5, plot_interval=99))
    campaign, s = service.repo.load("c")
    service.repo.save("c", s, campaign.version, last_turn=9)
    assert await BackgroundJobs(service).run("c") == 0  # not due before turn 10
    campaign, s = service.repo.load("c")
    service.repo.save("c", s, campaign.version, last_turn=10)
    assert await BackgroundJobs(service).run("c") == 1
    after = service.state("c")
    assert after.mystery_boxes["ledger"].resolved and not after.mystery_boxes["mask"].resolved
    assert after.mysteries_checked == 10
    assert await BackgroundJobs(service).run("c") == 0
    fake.assert_consumed()


# --- plot notes (FP-024) ----------------------------------------------------------------


@pytest.mark.feature("FP-024")
async def test_plot_notes_are_written_on_the_interval_and_reach_the_narrator(
    tmp_path: Path,
) -> None:
    plan = {
        "summary": "A stranger stirs the village.",
        "upcoming": ["The stranger is seen at night."],
        "tone": {"idealism": 3, "made_up": 4, "grit": 9},
    }
    fake = FakeGateway({"background": [scripts.dumps(plan)]})
    rules = CampaignRules(background_calls=5, mystery_cleanup_interval=99)
    service = _service(tmp_path, fake, small_state(), rules)
    campaign, s = service.repo.load("c")
    service.repo.save("c", s, campaign.version, last_turn=10)
    assert await BackgroundJobs(service).run("c") == 1
    notes = service.state("c").plot
    assert notes.turn == 10 and notes.tone == {"idealism": 3}  # unknown axes and levels dropped
    prompt = game_state(service.state("c"))
    assert "A stranger stirs the village." in prompt and "seen at night" in prompt
    rp = _service(
        tmp_path / "rp",
        FakeGateway({}),
        small_state(),
        CampaignRules(rp_mode=True, mystery_cleanup_interval=99),
    )
    campaign, s = rp.repo.load("c")
    rp.repo.save("c", s, campaign.version, last_turn=10)
    assert await BackgroundJobs(rp).run("c") == 0  # FP-167: no plot prompts in RP mode
    fake.assert_consumed()
