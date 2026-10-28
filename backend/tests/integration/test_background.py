"""Narrative quality and background work (FP-021, FP-022, FP-023, FP-025, FP-079, NF-12,
TI-10): slop detection per language, rewrite with an attempt cap, language lists, scene
summaries, short descriptions and the background budget."""

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.ai.budget import Budget
from app.ai.context import banned_tropes, game_state, system_prompt
from app.ai.fake import FakeGateway
from app.application.background_jobs import BackgroundJobs
from app.application.campaign_service import CampaignService
from app.application.prose import deslop
from app.domain import defs
from app.domain.naming import banned_patterns, name_problems
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.slop import detect, slop_lists, tokens
from app.persistence.repository import JsonCampaignRepository, SettingsRepository
from tests import scripts
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RULES = CampaignRules()
NOW = datetime(2026, 10, 14, tzinfo=UTC)


# --- language lists (NF-12) ----------------------------------------------------------------


@pytest.mark.feature("NF-12")
@pytest.mark.parametrize("language", ["en", "de", "de-AT", "en-GB"])
def test_lists_exist_for_english_and_german(language: str) -> None:
    lists = slop_lists(language)
    assert lists is not None and lists.words and lists.ngrams and lists.stopwords
    assert banned_tropes(language) and banned_patterns("npc", language)


@pytest.mark.feature("NF-12")
def test_a_missing_language_switches_the_detectors_off_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    defs.load_lang.cache_clear()
    with caplog.at_level(logging.WARNING):
        assert slop_lists.__wrapped__("fr") is None  # type: ignore[attr-defined]
    assert any(r.message == "language_list_missing" for r in caplog.records)
    assert banned_tropes("fr") == [] and banned_patterns("npc", "fr") is None
    assert name_problems("npc", ["Elara"], [], "fr") == []  # no English fallback
    assert "Elara" in name_problems("npc", ["Elara"], [], "de")[0]
    assert "Banned tropes" not in system_prompt(small_state().world, "fr")
    assert "Geheimnisvolles Klopfen" in system_prompt(small_state().world, "de")


# --- detection and rewrite (FP-021) ----------------------------------------------------------


@pytest.mark.feature("FP-021")
def test_overused_words_ngrams_and_patterns_are_found_only_in_the_new_prose() -> None:
    lists = slop_lists("en")
    assert lists is not None
    prose = "The harmonic resonance hummed. She took a deep breath. A beat."
    found = detect(prose, ["Plain words about a farm."] * 3, lists)
    assert {"harmonic", "resonance"} <= set(found.words)
    assert "took deep breath" in found.ngrams
    assert "Ban use of 'a beat' in prose." in found.regexes
    old_only = detect("A calm morning.", ["The harmonic resonance hummed."], lists)
    assert not old_only.any  # history alone does not count
    assert not detect("A calm and plain morning on the farm.", [], lists).any


@pytest.mark.feature("FP-021")
@pytest.mark.feature("NF-12")
def test_german_detection_uses_german_words_and_stopwords() -> None:
    lists = slop_lists("de")
    assert lists is not None
    found = detect("Ein Schauer lief ihr über den Rücken, plötzlich und unwillkürlich.", [], lists)
    assert {"plötzlich", "unwillkürlich"} <= set(found.words)
    assert "schauer lief rücken" in found.ngrams
    assert tokens("Über's Dach") == ["über's", "dach"]


def _story(state: GameState) -> GameState:
    state.history = [
        HistoryEntry(
            id=f"s{i}",
            role=Role.ASSISTANT,
            kind="player-action",
            content=f"Plain sentence number {i} about the harvest.",
        )
        for i in range(40)
    ]
    state.scenes = []
    return state


@pytest.mark.feature("FP-021")
async def test_the_rewrite_is_capped_and_always_delivers_text() -> None:
    state = small_state()
    sloppy = "The harmonic resonance hummed through the square."
    fake = FakeGateway({"slop": [sloppy, sloppy]})
    text, found = await deslop(fake, state, sloppy, RULES, turn_id=None)
    assert found is not None and "resonance" in found.words
    assert text == sloppy and len(fake.requests) == 2  # two attempts, then delivered as is
    fixed = FakeGateway({"slop": ["A low tone filled the square."]})
    text, _ = await deslop(fixed, state, sloppy, RULES, turn_id=None)
    assert text == "A low tone filled the square." and len(fixed.requests) == 1
    off, none = await deslop(
        FakeGateway({}), state, sloppy, CampaignRules(slop_attempts=0), turn_id=None
    )
    assert (off, none) == (sloppy, None)
    french = state.model_copy(update={"language": "fr"})
    assert (await deslop(FakeGateway({}), french, sloppy, RULES, turn_id=None))[1] is None
    budget = Budget(max_calls_per_turn=0, background_enabled=False)
    kept, _ = await deslop(FakeGateway({}, budget=budget), state, sloppy, RULES, turn_id="t")
    assert kept == sloppy  # budget refused: the original text


# --- prompt guidance and summaries in the prompt (FP-025, FP-023, FP-022) ----------------------


@pytest.mark.feature("FP-025")
@pytest.mark.feature("FP-022")
def test_guidance_and_tropes_reach_the_prompt() -> None:
    state = small_state()
    state.player_guidance = "Keep combat gritty."
    assert "<playerGuidance>\nKeep combat gritty.\n</playerGuidance>" in game_state(state)
    assert "Mysterious knocking sounds" in system_prompt(state.world, "en")


# --- background jobs (FP-023, FP-079, TI-10) --------------------------------------------------


def _service(
    tmp_path: Path, fake: FakeGateway, state: GameState, rules: CampaignRules = RULES
) -> CampaignService:
    repo = JsonCampaignRepository(tmp_path)
    repo.create("c", "Background", state)
    return CampaignService(
        repo, SettingsRepository(tmp_path), lambda: fake, rules=rules, now=lambda: NOW
    )


@pytest.mark.feature("FP-023")
async def test_old_story_becomes_scene_summaries_and_the_prompt_stays_small(tmp_path: Path) -> None:
    summary = scripts.dumps(
        {"summary": "The harvest began.", "quotes": [{"character": "Mira", "text": "Hurry!"}]}
    )
    fake = FakeGateway({"background": [summary]})
    service = _service(tmp_path, fake, _story(small_state()), CampaignRules(background_calls=1))
    assert await BackgroundJobs(service).run("c") == 1
    state = service.state("c")
    assert (state.scenes[0].start_entry_id, state.scenes[0].end_entry_id) == ("s0", "s19")
    prompt = game_state(state)
    assert "The harvest began." in prompt and 'Mira: "Hurry!"' in prompt
    assert "number 19 " not in prompt and "number 39 " in prompt


@pytest.mark.feature("FP-079")
async def test_missing_short_descriptions_are_filled_once(tmp_path: Path) -> None:
    state = small_state()
    state.locations["kitchen"].description = "Pots and a hearth."
    answer = scripts.dumps(
        {
            "items": [
                {"kind": "location", "id": "kitchen", "short_description": "A warm kitchen."},
                {"kind": "thing", "id": "sword", "short_description": "Not asked for."},
            ]
        }
    )
    service = _service(tmp_path, FakeGateway({"background": [answer]}), state)
    await BackgroundJobs(service).run("c")
    after = service.state("c")
    assert after.locations["kitchen"].short_description == "A warm kitchen."
    assert after.things["sword"].short_description == ""


@pytest.mark.feature("TI-10")
async def test_background_jobs_never_exceed_their_budget(tmp_path: Path) -> None:
    state = _story(small_state())
    state.locations["kitchen"].description = "Pots."
    off = Budget(max_calls_per_turn=6, background_enabled=False)
    service = _service(tmp_path, FakeGateway({}, budget=off), state)
    assert await BackgroundJobs(service).run("c") == 0  # disabled: no call at all
    summary = scripts.dumps({"summary": "Harvest."})
    capped = _service(
        tmp_path / "2",
        FakeGateway({"background": [summary]}),
        state,
        CampaignRules(background_calls=1),
    )
    assert await BackgroundJobs(capped).run("c") == 1  # the second job waits for the next turn
    assert capped.state("c").locations["kitchen"].short_description == ""
    async with capped.exclusive("c"):  # a running turn: the jobs step aside
        assert await BackgroundJobs(capped).run("c") == 0


class _Slow(FakeGateway):
    """Holds each answer until `go` is set, like a slow provider."""

    go = asyncio.Event()

    async def complete_structured(self, req: Any) -> Any:
        await self.go.wait()
        return await super().complete_structured(req)


@pytest.mark.feature("TI-10")
async def test_the_player_is_never_locked_out_and_a_stale_job_result_is_dropped(
    tmp_path: Path,
) -> None:
    _Slow.go = asyncio.Event()
    summary = scripts.dumps({"summary": "Harvest."})
    service = _service(tmp_path, _Slow({"background": [summary]}), _story(small_state()))
    job = asyncio.create_task(BackgroundJobs(service).run("c"))
    await asyncio.sleep(0)  # the job has loaded and is waiting for the provider
    async with service.exclusive("c"):  # a turn starts meanwhile: no 409
        campaign, state = service.repo.load("c")
        service.repo.save("c", state, campaign.version)
    _Slow.go.set()
    assert await job == 1
    assert service.state("c").scenes == []  # computed on the old state: dropped


@pytest.mark.feature("FP-012")
@pytest.mark.feature("FP-047")
async def test_npcs_from_npc_appear_get_their_full_values_in_the_background(
    tmp_path: Path,
) -> None:
    """B8-09: a character the story let appear is a sketch; a background call fills in class,
    race, attributes, goals, memories of their past and belongings like a generated one,
    once."""
    state = small_state()
    mira = state.actors["mira"]
    mira.sketch, mira.class_name, mira.attributes["wisdom"] = True, "", 10
    answer = scripts.dumps(
        {
            "npcs": [
                {
                    "actor_id": "mira",
                    "class_name": "Cook",
                    "race": "Human",
                    "attributes": {"wisdom": "excellent", "luck": "excellent"},
                    "goals": ["Open an inn"],
                    "memories": ["My mother taught me to cook."],
                    "currency": 12,
                    "items": [{"name": "Ladle", "description": "A big ladle."}],
                },
                {"actor_id": "hero", "class_name": "Not asked"},
            ]
        }
    )
    one = CampaignRules(background_calls=1)
    service = _service(tmp_path, FakeGateway({"background": [answer]}), state, one)
    assert await BackgroundJobs(service).run("c") == 1
    after = service.state("c")
    cook = after.actors["mira"]
    assert (cook.sketch, cook.class_name, cook.race, cook.currency) == (False, "Cook", "Human", 12)
    assert cook.attributes["wisdom"] >= 15 and "luck" not in cook.attributes
    assert cook.personality.goals == ["Open an inn"]
    assert cook.important_memories == ["My mother taught me to cook.", "The hero praised my soup."]
    assert any(after.things[i].name == "Ladle" for i in cook.inventory)
    assert after.actors["hero"].class_name == state.actors["hero"].class_name
    assert not [a for a in after.actors.values() if a.sketch]  # done once


@pytest.mark.feature("FP-012")
def test_npc_appear_makes_a_sketch() -> None:
    from app.ai.proposals import apply_changes
    from app.ai.schemas.changes import NpcAppear

    state = apply_changes(
        small_state(), [NpcAppear(type="npc_appear", name="Tobin", description="A boy.")], RULES
    ).state
    (tobin,) = [a for a in state.actors.values() if a.name == "Tobin"]
    assert tobin.sketch
