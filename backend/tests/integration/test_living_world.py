"""Living world, part one (NF-14): routines and NPC movement over exits with travel time.
The fixture: Mira (not in the party here) lives in the kitchen and works at the square;
square ↔ kitchen takes 7 minutes."""

from pathlib import Path

import pytest

from app.ai.budget import Budget
from app.ai.fake import FakeGateway
from app.ai.proposals import apply_all, apply_changes
from app.ai.schemas.changes import PickUp
from app.application.background_jobs import BackgroundJobs, offscreen_places
from app.application.campaign_service import CampaignService
from app.application.generation_service import GenerationService
from app.domain.characters.actor import Ability, Routine, Sighting
from app.domain.commands import AdvanceTime, MoveActor, VisitLocation
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState, invariant_violations
from app.domain.story.history import HistoryEntry
from app.domain.world.clock import Segment
from app.domain.world.exits import Exit
from app.domain.world.living import WhileAway, departure_offset
from app.domain.world.location import Location
from app.domain.world.time import GameTime
from tests import scripts
from tests.factories import small_state
from tests.integration.test_background import _service
from tests.integration.test_generation import _world

RULES = CampaignRules()
NIGHT = GameTime(day_index=3, minute=23 * 60)  # 23:00


def _state(at: GameTime = NIGHT) -> GameState:
    state = small_state()
    state.time = at
    for e in state.exits.values():
        e.travel_minutes = 7
    hero, mira = state.actors["hero"], state.actors["mira"]
    hero.party_member_ids = []
    mira.location_id = "kitchen"
    mira.routine = Routine(
        schedule={
            Segment.NIGHT: "kitchen",
            Segment.DAWN: "kitchen",
            Segment.DAY: "square",
            Segment.DUSK: "square",
        }
    )
    hero.location_id = "square"
    return state


def _advance(state: GameState, minutes: int) -> GameState:
    return apply_all(state, [AdvanceTime(minutes=minutes)], RULES)


@pytest.mark.feature("NF-14")
def test_home_at_night_at_work_by_day_and_the_walk_takes_its_time() -> None:
    state = _advance(_state(), 60)  # 00:00: night, at home
    assert state.actors["mira"].location_id == "kitchen"
    morning = _advance(state, 8 * 60)  # 08:00: day begins
    offset = departure_offset("mira", 4)
    mira = morning.actors["mira"]
    # the day began at 08:00 exactly: she leaves after her offset and walks 7 minutes
    assert mira.location_id == "kitchen" and mira.journey is not None
    assert mira.journey.legs[0].arrives == GameTime(day_index=4, minute=480 + offset + 7)
    later = _advance(morning, 60)
    assert later.actors["mira"].location_id == "square" and later.actors["mira"].journey is None
    evening = _advance(later, 13 * 60)  # 22:00: night again
    assert evening.actors["mira"].location_id == "kitchen"
    assert invariant_violations(evening) == []


@pytest.mark.feature("NF-14")
def test_the_simulation_is_reproducible_and_leaves_the_rng_alone() -> None:
    a, b = _advance(_state(), 10 * 60), _advance(_state(), 10 * 60)
    assert a.actors == b.actors and a.history == b.history
    assert a.rng == _state().rng  # no draw from the campaign RNG
    assert len({departure_offset("mira", d) for d in range(20)}) > 1  # varies by day


@pytest.mark.feature("NF-14")
def test_comings_and_goings_where_the_player_is_are_recorded() -> None:
    day = _advance(_state(), 10 * 60)  # 09:00
    arrived = [h for h in day.history if h.kind == "npc-arrived"]
    assert [(h.content, h.location_id) for h in arrived] == [("Mira ← Kitchen", "square")]
    night = _advance(day, 13 * 60)
    assert [h.content for h in night.history if h.kind == "npc-departed"] == ["Mira → Kitchen"]


@pytest.mark.feature("NF-14")
def test_party_members_the_dead_and_story_moves_take_precedence() -> None:
    state = _state()
    state.actors["hero"].party_member_ids = ["mira"]
    state.actors["mira"].location_id = "square"
    assert _advance(state, 2 * 60).actors["mira"].location_id == "square"  # follows the player
    dead = _state()
    dead.actors["mira"].is_dead = True
    assert _advance(dead, 10 * 60).actors["mira"].location_id == "kitchen"
    walking = _advance(_state(GameTime(day_index=4, minute=479)), 2)
    assert walking.actors["mira"].journey is not None
    moved = apply_all(walking, [MoveActor(actor_id="mira", location_id="cellar")], RULES)
    assert moved.actors["mira"].journey is None  # the story moved her: plans start over


@pytest.mark.feature("NF-14")
@pytest.mark.anyio
async def test_generated_residents_get_routines_with_place_ids() -> None:
    """Routine entries name places of the region; one the model invents is dropped instead of
    refusing the whole location (B8 smoke: the start location failed twice over invented
    places). A resident without a single known place has no routine, like a visitor."""
    state = await _world()
    plan = scripts.details("Mill Keeper", "Drifter")
    plan["npcs"][0]["routine"] = {"night": "Village Green", "day": "Old Mill", "dusk": "Atlantis"}
    plan["npcs"][1]["routine"] = {"day": "Atlantis"}
    fake = FakeGateway({"generation": [scripts.dumps(plan)]})
    expanded = await GenerationService(fake).expand(state, "old-mill")
    fake.assert_consumed()  # no repair call
    routine = expanded.actors["mill-keeper"].routine
    assert routine is not None
    assert routine.schedule == {Segment.NIGHT: "village-green", Segment.DAY: "old-mill"}
    assert expanded.actors["drifter"].routine is None


# --- offscreen actions of important characters (S41: NF-14 II, FP-029) ----------------------


def _offscreen_world(tmp_path: Path, answer: str | None, **rules: int) -> CampaignService:
    state = _state(GameTime(day_index=3, minute=7 * 60 + 30))  # 07:30: the 07:00 mark passed
    state.offscreen_checked = GameTime(day_index=3, minute=6 * 60)
    state.actors["mira"].important = True
    fake = FakeGateway({"background": [answer]} if answer else {})
    return _service(tmp_path, fake, state, CampaignRules(background_calls=1, **rules))


OFFSCREEN = scripts.dumps(
    {
        "actions": [
            {
                "actor_id": "mira",
                "summary": "Mira baked bread and set out to sell it.",
                "goals": ["Sell the bread"],
                "travel_to": "square",
                "changes": [
                    {"type": "item_appear", "name": "Bread"},
                    {"type": "damage", "actor_id": "hero", "severity": "high"},  # not there
                    {"type": "xp", "amount": 50},
                    {
                        "type": "pick_up",
                        "actor_id": "mira",
                        "thing_id": "ghost",
                    },  # invalid  # not allowed offscreen
                ],
            },
            {"actor_id": "hero", "summary": "The player acts?"},  # not a candidate: dropped
        ]
    }
)


@pytest.mark.feature("NF-14")
@pytest.mark.feature("FP-029")
@pytest.mark.anyio
async def test_important_characters_act_at_the_checkpoints_through_the_same_validation(
    tmp_path: Path,
) -> None:
    service = _offscreen_world(tmp_path, OFFSCREEN)
    before = service.state("c")
    assert await BackgroundJobs(service).run("c") == 1
    after = service.state("c")
    mira, hero = after.actors["mira"], after.actors["hero"]
    assert [t.name for t in after.things.values() if t.name == "Bread"] == ["Bread"]
    assert hero == before.actors["hero"]  # nothing reaches the player
    assert mira.personality.goals == ["Sell the bread"] and mira.last_offscreen == after.time
    assert mira.journey is not None and mira.journey.errand  # she walks; arrival takes time
    note = after.history[-1]
    assert (note.kind, note.location_id) == ("offscreen", "kitchen")
    assert after.offscreen_checked == after.time
    # the invalid one fails the player's validation at that place, too (and was dropped)
    same = apply_changes(
        before, [PickUp(type="pick_up", actor_id="mira", thing_id="ghost")], RULES, at="kitchen"
    )
    assert same.rejected and not same.applied
    assert await BackgroundJobs(service).run("c") == 0  # no new checkpoint: no call
    walked = _advance(after, 10)
    assert walked.actors["mira"].location_id == "square" and walked.actors["mira"].journey is None
    home = _advance(walked, 15 * 60)  # errand done: her routine (night: kitchen) resumes
    assert home.actors["mira"].location_id == "kitchen"


@pytest.mark.feature("NF-14")
@pytest.mark.feature("TI-10")
@pytest.mark.anyio
async def test_offscreen_respects_the_background_budget_and_is_reproducible(
    tmp_path: Path,
) -> None:
    disabled = _offscreen_world(tmp_path / "off", None)
    disabled.gateway = lambda: FakeGateway(  # type: ignore[method-assign]
        {}, budget=Budget(max_calls_per_turn=6, background_enabled=False)
    )
    assert await BackgroundJobs(disabled).run("c") == 0
    assert disabled.state("c").offscreen_checked == GameTime(day_index=3, minute=6 * 60)
    nobody = _offscreen_world(tmp_path / "none", None, offscreen_npcs=0)
    assert await BackgroundJobs(nobody).run("c") == 0  # nobody to ask: only the mark moves
    assert nobody.state("c").offscreen_checked == nobody.state("c").time
    first = _offscreen_world(tmp_path / "first", None)
    s = first.state("c")
    campaign, _ = first.repo.load("c")
    s.offscreen_checked = None
    first.repo.save("c", s, campaign.version)
    assert await BackgroundJobs(first).run("c") == 0  # first sight: only the mark
    runs = []
    for name in ("a", "b"):
        service = _offscreen_world(tmp_path / name, OFFSCREEN)
        await BackgroundJobs(service).run("c")
        runs.append(service.state("c"))
    assert runs[0].actors == runs[1].actors and runs[0].things == runs[1].things


@pytest.mark.feature("NF-14")
@pytest.mark.anyio
async def test_offscreen_asks_only_able_characters_about_nearby_places(tmp_path: Path) -> None:
    state = small_state()
    state.locations["far"] = Location(id="far", name="Far", region_id="wilds")
    state.exits["e5"] = Exit(id="e5", from_location_id="cellar", to_location_id="far", name="Far")
    mira = state.actors["mira"]
    mira.location_id = "kitchen"
    # her region and one exit beyond; not the far wilds, not stubs
    assert [p.id for p in offscreen_places(state, [mira])] == ["cellar", "kitchen", "square"]
    service = _offscreen_world(tmp_path, OFFSCREEN)
    campaign, s = service.repo.load("c")
    s.actors["mira"].is_incapacitated = True
    service.repo.save("c", s, campaign.version)
    assert await BackgroundJobs(service).run("c") == 0  # unconscious: nobody to ask


@pytest.mark.feature("NF-14")
@pytest.mark.anyio
async def test_important_characters_stay_within_the_region_quota() -> None:
    state = await _world()
    state.regions["millbrook-hamlet"].important_npcs = 1  # legacy numImportantNPCs (0-4)
    plan = scripts.details("Mill Keeper")
    plan["npcs"] = [dict(plan["npcs"][0], name=n, important=True) for n in ("Ada", "Bo")]
    fake = FakeGateway({"generation": [scripts.dumps(plan)]})
    expanded = await GenerationService(fake).expand(state, "old-mill")
    assert "at most 1 here" in fake.requests[0].messages[-1].content
    assert [expanded.actors[i].important for i in ("ada", "bo")] == [True, False]


# --- while you were away (B8-01: FP-028, FAST-5, FAST-6, TIME-6) -----------------------------


@pytest.mark.feature("FP-028")
@pytest.mark.anyio
async def test_returning_after_the_threshold_tells_once_what_happened_while_away(
    tmp_path: Path,
) -> None:
    """Mira was seen at home, the hero spends the night in the cellar; by morning Mira went to
    work, a rat moved in and something was noted in the kitchen. Back home, exactly one
    `while-away` entry lists that; a quick second return (under 30 minutes) lists nothing."""
    state = _state()
    state.exits["e5"] = Exit(
        id="e5", from_location_id="cellar", to_location_id="kitchen", name="Ladder"
    )
    state.actors["hero"].abilities = [Ability(name=f"Knack {i}") for i in range(3)]
    state.scheduled_events = {}
    service = _service(tmp_path, FakeGateway({}), state)
    await service.move("c", "e1")  # first visit: nothing to tell
    await service.move("c", "e4")  # down into the cellar; Mira stays in the kitchen
    campaign, state = service.repo.load("c")
    state = _advance(state, 11 * 60)  # 10:23 the next day
    state.actors["rat"] = state.actors["mira"].model_copy(
        update={
            "id": "rat",
            "name": "Rat",
            "routine": None,
            "location_id": "kitchen",
            "last_seen": None,
        }
    )
    note = HistoryEntry(
        id="h-off", role="system", kind="offscreen", location_id="kitchen", time=state.time
    )
    state.history.append(note)
    service.repo.save("c", state, campaign.version)

    await service.move("c", "e5")
    await service.move("c", "e4")
    await service.move("c", "e5")  # back again within minutes

    entries = [h for h in service.state("c").history if h.kind == "while-away"]
    assert len(entries) == 1 and entries[0].location_id == "kitchen"
    away = WhileAway.model_validate_json(entries[0].content)
    assert (away.left, away.arrived, away.entry_ids) == (["mira"], ["rat"], ["h-off"])
    assert away.minutes >= 11 * 60


@pytest.mark.feature("FP-028")
def test_fast6_a_teleport_only_marks_the_visit() -> None:
    """FAST-6: the game master's teleport tells nothing and sees nobody; a normal arrival
    after the same absence does both."""
    state = _state()
    state.locations["kitchen"].visited = True
    state.locations["kitchen"].last_visited = GameTime(day_index=1, minute=0)
    state.actors["hero"].location_id = "kitchen"
    commands = [VisitLocation(location_id="kitchen", mode="teleport")]
    quiet = apply_all(state, commands, RULES)
    assert not [h for h in quiet.history if h.kind == "while-away"]
    assert quiet.actors["mira"].last_seen is None
    loud = apply_all(state, [VisitLocation(location_id="kitchen")], RULES)
    assert len([h for h in loud.history if h.kind == "while-away"]) == 1
    assert loud.actors["mira"].last_seen == Sighting(location_id="kitchen", time=state.time)


@pytest.mark.feature("NF-14")
def test_a_long_jump_walks_through_every_part_of_the_day() -> None:
    """B8-14: three days at once are three working days for Mira, every coming and going at
    the square on record, the same as advancing hour by hour."""
    at_once = _advance(_state(), 72 * 60)
    stepwise = _state()
    for _ in range(72):
        stepwise = _advance(stepwise, 60)
    kinds = [h.kind for h in at_once.history]
    assert (kinds.count("npc-arrived"), kinds.count("npc-departed")) == (3, 3)
    assert [(h.kind, h.time) for h in at_once.history] == [
        (h.kind, h.time) for h in stepwise.history
    ]
    assert at_once.actors["mira"].location_id == stepwise.actors["mira"].location_id


@pytest.mark.anyio
@pytest.mark.feature("NF-14")
@pytest.mark.feature("FP-028")
async def test_world_news_lists_only_what_the_player_witnessed_or_was_told(
    tmp_path: Path,
) -> None:
    """S42: news are comings and goings seen by the player, while-away reports and the
    offscreen events they tell of; an offscreen event nobody told of stays unknown.
    Whereabouts are the last sightings."""
    from app.application.world_news import world_news

    state = _state()
    state.exits["e5"] = Exit(
        id="e5", from_location_id="cellar", to_location_id="kitchen", name="Ladder"
    )
    state.actors["hero"].abilities = [Ability(name=f"Knack {i}") for i in range(3)]
    state.scheduled_events = {}
    service = _service(tmp_path, FakeGateway({}), state)
    await service.move("c", "e1")
    await service.move("c", "e4")
    campaign, state = service.repo.load("c")
    state = _advance(state, 11 * 60)
    told = HistoryEntry(
        id="h-off",
        role="system",
        kind="offscreen",
        content="Mira baked.",
        location_id="kitchen",
        time=state.time,
    )
    secret = HistoryEntry(
        id="h-far",
        role="system",
        kind="offscreen",
        content="Far away.",
        location_id="cellar",
        time=state.time,
    )
    state.history.extend([told, secret])
    service.repo.save("c", state, campaign.version)
    await service.move("c", "e5")

    news = world_news(service.state("c"))

    kinds = [(item.entry.kind, item.heard) for item in news.items]
    assert ("while-away", False) in kinds and ("offscreen", True) in kinds
    assert "h-far" not in {item.entry.id for item in news.items}
    times = [item.entry.time.total_minutes for item in news.items if item.entry.time]
    assert times == sorted(times, reverse=True)
    mira = next(w for w in news.whereabouts if w.actor_id == "mira")
    assert mira.name == "Mira" and mira.location_name
    assert news.names["kitchen"] == service.state("c").locations["kitchen"].name
