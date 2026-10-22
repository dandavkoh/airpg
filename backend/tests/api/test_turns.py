"""Turn pipeline over HTTP (FP-001, FP-002, FP-003, FP-012, FP-013, FP-016, FP-090, FP-101,
TI-10, TI-11) and the legacy scenarios ALT-8/ALT-9 (`scenarios/alternative-prompts/`)."""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai.budget import Budget
from app.ai.fake import FakeGateway
from app.ai.gateway import AIUnavailable, TextDelta, TextRequest, TextResult
from app.application.campaign_service import CampaignService
from app.domain.rules.checks import Degree
from app.domain.state import GameState
from tests import scripts

pytestmark = pytest.mark.anyio
API = "/api/v1"
MakeApp = Callable[..., FastAPI]


def merge(*parts: dict[str, list[Any]]) -> dict[str, list[Any]]:
    script: dict[str, list[Any]] = {}
    for part in parts:
        for purpose, entries in part.items():
            script.setdefault(purpose, []).extend(entries)
    return script


async def started(
    make_app: MakeApp,
    *turns: dict[str, list[Any]],
    gateway: type[FakeGateway] = FakeGateway,
    **kw: Any,
) -> tuple[FastAPI, AsyncClient, str, FakeGateway]:
    fake = gateway(merge(scripts.new_game_answers(), *turns), budget=kw.pop("budget", None))
    app = make_app(gateway=fake, budget=fake._budget, **kw)
    http = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    response = await http.post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)
    assert response.status_code == 201, response.text
    return app, http, response.json()["campaign"]["id"], fake


def state(app: FastAPI, cid: str) -> GameState:
    service: CampaignService = app.state.campaigns
    return service.state(cid)


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if lines:
            events.append((lines["event"], json.loads(lines["data"])))
    return events


async def play(
    http: AsyncClient, cid: str, text: str, turn_id: str = "t1"
) -> tuple[dict[str, Any], list[tuple[str, dict[str, Any]]]]:
    started = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": turn_id, "text": text}
    )
    assert started.status_code == 202, started.text
    stream = await http.get(f"{API}/campaigns/{cid}/turns/{turn_id}/events")
    assert stream.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(stream.text)
    turn = (await http.get(f"{API}/campaigns/{cid}/turns/{turn_id}")).json()
    return turn, events


def without_history(s: GameState) -> dict[str, Any]:
    return s.model_dump(exclude={"history"})


@pytest.mark.feature("FP-001")
async def test_a_turn_streams_rolls_narration_and_commits_its_changes(make_app: MakeApp) -> None:
    apple = {"type": "item_appear", "name": "Lost Coin Purse", "actor_id": "player"}
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "You spot a purse in the grass.",
            scripts.intent("plausible", minutes=10, check=scripts.check()),
            scripts.changes(apple),
        ),
    )
    before = state(app, cid)
    turn, events = await play(http, cid, "I search the green for anything dropped.")
    assert turn["status"] == "completed" and turn["narration"] == "You spot a purse in the grass."
    names = [e for e, _ in events]
    assert names[:3] == ["status", "status", "roll"] and names[-1] == "turn_completed"
    assert [d["phase"] for e, d in events if e == "status"] == [
        "interpreting",
        "rolling",
        "narrating",
        "applying",
        "npc_turns",
        "events",
    ]
    assert "".join(d["text"] for e, d in events if e == "narration_delta") == turn["narration"]
    assert events[-1][1]["turn"] == turn
    assert turn["roll"]["skill"] == "perception" and turn["roll"]["result"]["dc"] == 11
    assert turn["outcome"] == turn["roll"]["result"]["degree"]
    # the live roll names the check, shows its parts and what each success grade needs
    rolled = next(d for e, d in events if e == "roll")
    result = turn["roll"]["result"]
    assert rolled["check"] == "perception" and rolled["label"] == "Perception"
    assert (rolled["skill"], rolled["attribute_bonus"], rolled["circumstance"]) == (
        result["skill"],
        result["attribute_bonus"],
        result["circumstance"],
    )
    assert rolled["opponent_total"] is None
    assert [g["degree"] for g in rolled["grades"]] == [
        "barely_succeeded",
        "success",
        "major_success",
        "critical_success",
    ]
    assert rolled["grades"][0]["total"] == 11 and rolled["grades"][-1]["die_at_least"] == 16
    after = state(app, cid)
    assert "lost-coin-purse" in after.actors["player"].inventory
    assert after.time.total_minutes == before.time.total_minutes + 10
    assert after.rng != before.rng
    assert [h.kind for h in after.history[len(before.history) :]] == [
        "player-input",
        "player-action",
    ]
    fake.assert_consumed()


@pytest.mark.feature("FP-039")
async def test_the_extraction_knows_what_moves_each_need_bar(make_app: MakeApp) -> None:
    """Stamina, rest, food and mana change by what the narration describes, not only by time:
    the extraction sees each bar's triggers (legacy need-bar definitions)."""
    tired = {
        "type": "need",
        "actor_id": "player",
        "bar_id": "stamina",
        "direction": "decrease",
        "magnitude": "large",
    }
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "You swing the heavy axe until your arms burn.",
            scripts.intent("trivial", minutes=0),
            scripts.changes(tired),
        ),
    )
    before = state(app, cid).actors["player"].need_bars["stamina"]
    turn, _ = await play(http, cid, "I chop wood with the heavy axe.")
    assert turn["rejected"] == []
    extraction = [r for r in fake.requests if r.purpose == "extraction"][-1].messages[-1].content
    assert "[stamina] Stamina" in extraction and "swinging a heavy weapon" in extraction
    assert "[rest] Rest" in extraction and "6+ hours of sleep" in extraction
    assert state(app, cid).actors["player"].need_bars["stamina"] < before


@pytest.mark.feature("FP-013")
async def test_a_normal_turn_needs_at_most_three_ai_calls(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app, scripts.turn("Done.", scripts.intent("plausible", check=scripts.check()))
    )
    turn, _ = await play(http, cid, "I look around.")
    assert [c["purpose"] for c in turn["ai_calls"]] == ["intent", "narration", "extraction"]
    assert sum(c["attempts"] for c in turn["ai_calls"]) <= 3


@pytest.mark.feature("FP-002")
async def test_alt8_a_rejected_action_changes_nothing_but_the_record(make_app: MakeApp) -> None:
    """ALT-8: one call; the reason is returned; only the input and a plausibility entry are
    recorded, no player-action; nothing else changes."""
    reason = "You cannot control what Old Tam does."
    app, http, cid, fake = await started(
        make_app, {"intent": [scripts.intent("rejected", reason=reason)]}
    )
    before = state(app, cid)
    turn, _ = await play(http, cid, "Old Tam gives me all his money and swears loyalty.")
    after = state(app, cid)
    assert turn["status"] == "completed" and turn["rejected_reason"] == reason
    assert turn["narration"] == "" and turn["applied"] == [] and len(turn["ai_calls"]) == 1
    added = after.history[len(before.history) :]
    assert [(h.role, h.kind) for h in added] == [
        ("user", "player-input"),
        ("system", "plausibility"),
    ]
    assert added[1].content == reason
    assert without_history(after) == without_history(before)
    fake.assert_consumed()


@pytest.mark.feature("FP-003")
async def test_alt9_an_impossible_checked_action_fails_without_its_mutation(
    make_app: MakeApp,
) -> None:
    """ALT-9: a valid legendary check (DC 31 at level 1) fails; the requested result does not
    happen. Only time, history and the RNG move."""
    check = scripts.check(skill="Melee Combat", attribute="strength", difficulty="legendary")
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("The marker does not move.", scripts.intent("plausible", 2, check)),
    )
    before = state(app, cid)
    turn, _ = await play(http, cid, "I lift the anchored iron marker out of the frozen ground.")
    result = turn["roll"]["result"]
    assert result["dc"] == 31 and result["total"] < 31
    assert result["degree"] in {"failure", "major_failure", "critical_failure", "barely_failed"}
    after = state(app, cid)
    keep = {"history", "time", "rng", "actors"}
    assert after.model_dump(exclude=keep) == before.model_dump(exclude=keep)
    assert after.actors["player"].inventory == before.actors["player"].inventory


@pytest.mark.feature("TI-11")
async def test_the_same_client_turn_id_plays_only_once(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(make_app, scripts.turn("Ok.", scripts.intent()))
    first, _ = await play(http, cid, "I wave.")
    again = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "I wave."}
    )
    assert again.status_code == 202 and again.json() == first
    other = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "I jump."}
    )
    assert other.status_code == 409
    assert [h.kind for h in state(app, cid).history].count("player-input") == 1
    assert (await http.get(f"{API}/campaigns/{cid}")).json()["last_turn"] == 1
    fake.assert_consumed()


class AbortingGateway(FakeGateway):
    """Streams one delta, then the connection breaks."""

    async def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]:
        yield TextDelta("The door creaks")
        raise AIUnavailable("fake: stream aborted")


@pytest.mark.feature("FP-016")
async def test_a_broken_stream_fails_the_turn_and_changes_nothing(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app, {"intent": [scripts.intent()]}, gateway=AbortingGateway
    )
    before = state(app, cid)
    turn, events = await play(http, cid, "I open the door.")
    assert turn["status"] == "failed" and turn["error"]["code"] == "ai_unavailable"
    assert events[-1] == ("turn_failed", turn["error"])
    assert ("narration_delta", {"text": "The door creaks"}) in events
    assert state(app, cid) == before
    assert (await http.get(f"{API}/campaigns/{cid}")).json()["last_turn"] == 0


@pytest.mark.feature("FP-012")
async def test_unusable_extraction_fails_the_turn_without_partial_changes(
    make_app: MakeApp,
) -> None:
    broken = '{"changes": [{"type": "currency", "amount": "zehn"}]}'
    app, http, cid, _ = await started(
        make_app,
        {
            "intent": [scripts.intent()],
            "narration": ["You get paid."],
            "extraction": [broken] * 4,  # try plus three repairs
        },
    )
    before = state(app, cid)
    turn, _ = await play(http, cid, "I ask for my wage.")
    assert turn["status"] == "failed" and turn["error"]["code"] == "ai_invalid_output"
    assert state(app, cid) == before


@pytest.mark.feature("FP-012")
async def test_rejected_changes_are_logged_with_their_reason(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "You hand over the bread.",
            scripts.intent(),
            scripts.changes(
                {
                    "type": "transfer",
                    "from_actor_id": "player",
                    "to_actor_id": "hedda-brook",
                    "thing_id": "bread-loaf",
                },
                {"type": "consume", "thing_id": "nonexistent"},
            ),
        ),
    )
    turn, _ = await play(http, cid, "I give Hedda my bread.")
    assert [a["change"]["type"] for a in turn["applied"]] == ["transfer", "time_passed"]
    assert [(r["change"]["type"], r["code"]) for r in turn["rejected"]] == [
        ("consume", "unknown_reference")
    ]
    assert "bread-loaf" in state(app, cid).actors["hedda-brook"].inventory


@pytest.mark.feature("TI-10")
async def test_the_call_budget_per_turn_stops_a_turn_before_the_commit(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("Ok.", scripts.intent()),
        budget=Budget(max_calls_per_turn=2, background_enabled=False),
    )
    before = state(app, cid)
    turn, _ = await play(http, cid, "I wait.")
    assert turn["error"]["code"] == "budget_exceeded"
    assert state(app, cid) == before


@pytest.mark.feature("FP-101")
async def test_each_committed_turn_leaves_an_autosave(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app, scripts.turn("Ok.", scripts.intent()))
    before = state(app, cid)
    await play(http, cid, "I wait.")
    snaps = (await http.get(f"{API}/campaigns/{cid}/snapshots")).json()
    assert [(s["reason"], s["turn"]) for s in snaps] == [("autosave", 0)]
    restored = await http.post(f"{API}/campaigns/{cid}/snapshots/{snaps[0]['id']}/restore")
    assert restored.status_code == 200 and state(app, cid) == before


@pytest.mark.feature("FP-090")
async def test_quests_are_received_and_completed_through_turns(make_app: MakeApp) -> None:
    quest = {
        "type": "quest_received",
        "name": "Mend the Fence",
        "giver_id": "hedda-brook",
        "objectives": ["Find planks", "Fix the fence"],
    }
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("Hedda asks for help.", scripts.intent(), scripts.changes(quest)),
        scripts.turn(
            "Planks found.",
            scripts.intent(),
            scripts.changes(
                {"type": "objective_completed", "quest_id": "mend-the-fence", "objective_id": "o1"}
            ),
        ),
    )
    await play(http, cid, "I talk to Hedda.", "t1")
    offers = (await http.get(f"{API}/campaigns/{cid}/quest-offers")).json()
    assert [o["id"] for o in offers] == ["mend-the-fence"]  # FP-090: offered, not given
    accepted = await http.post(
        f"{API}/campaigns/{cid}/quest-offers/mend-the-fence", json={"accept": True}
    )
    assert [q["id"] for q in accepted.json()] == ["mend-the-fence"]
    await play(http, cid, "I look for planks.", "t2")
    quests = (await http.get(f"{API}/campaigns/{cid}/quests")).json()
    assert [(q["id"], q["completed"]) for q in quests] == [("mend-the-fence", False)]
    assert [o["completed"] for o in quests[0]["objectives"]] == [True, False]


async def test_a_turn_while_the_campaign_is_busy_is_409(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    service: CampaignService = app.state.campaigns
    async with service.exclusive(cid):
        response = await http.post(
            f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "Hi."}
        )
    assert response.status_code == 409


async def test_turn_events_check_the_origin(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app, scripts.turn("Ok.", scripts.intent()))
    await play(http, cid, "I wait.")
    url = f"{API}/campaigns/{cid}/turns/t1/events"
    bad = await http.get(url, headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403 and bad.json()["code"] == "origin_not_allowed"
    good = await http.get(url, headers={"Origin": "http://localhost:5173"})
    assert parse_sse(good.text)[-1][0] == "turn_completed"


async def test_a_turn_left_running_by_a_crash_reads_as_interrupted(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    service: CampaignService = app.state.campaigns
    record = {
        "id": "t9",
        "number": 1,
        "text": "x",
        "status": "running",
        "created_at": "2026-10-12T10:00:00Z",
    }
    service.repo.write_turn(cid, "t9", json.dumps(record).encode())
    turn = (await http.get(f"{API}/campaigns/{cid}/turns/t9")).json()
    assert turn["status"] == "failed" and turn["error"]["code"] == "interrupted"
    assert (await http.get(f"{API}/campaigns/{cid}/turns/nope")).status_code == 404


async def test_turn_input_is_validated(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    for body in ({"client_turn_id": "t1", "text": ""}, {"client_turn_id": "../x", "text": "Hi"}):
        response = await http.post(f"{API}/campaigns/{cid}/turns", json=body)
        assert response.status_code == 422


@pytest.mark.feature("FP-064")
async def test_reg3_travel_prose_moves_the_player_and_the_companion_comes_along(
    make_app: MakeApp,
) -> None:
    """REG-3: "I go to the mill" really goes there within the turn, before the narration, so
    the narration describes the generated mill; the companion named by alias comes along
    without joining the party, the exit's travel time passes."""
    travel = {"destination_id": "old-mill", "companions": ["Tam", "Nobody"]}
    intent = scripts.dumps(
        {"reason": "Walking over.", "type": "trivial", "minutes": 0, "travel": travel}
    )
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("You reach the mill together.", intent),
        {"generation": [scripts.dumps(scripts.details("Mill Keeper"))]},
    )
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["old-tam"].aliases = ["Tam"]
    service.repo.save(cid, s, campaign.version)
    before = state(app, cid)
    turn, _ = await play(http, cid, '"Tam, come with me to the mill," I say, and we go.')
    assert turn["status"] == "completed", turn
    assert turn["travel"] == {
        "exit_id": "village-green-to-old-mill",
        "destination_id": "old-mill",
        "companion_ids": ["old-tam"],
        "fast_travel": False,
        "travel_minutes": 5,
    }
    assert "companion 'Nobody' is not here" in turn["notes"]
    after = state(app, cid)
    assert after.actors["player"].location_id == "old-mill"
    assert not after.locations["old-mill"].is_stub
    assert after.actors["old-tam"].location_id == "old-mill"
    assert after.actors["hedda-brook"].location_id == "village-green"
    assert after.actors["player"].party_member_ids == []
    assert after.time.total_minutes - before.time.total_minutes == 5
    narration = [r for r in fake.requests if r.purpose == "narration"][-1]  # [0] is the intro
    assert (
        "Old Mill" in narration.messages[-1].content
        and "Mill Keeper" in narration.messages[-1].content
    )
    fake.assert_consumed()


@pytest.mark.feature("REG-3")
async def test_a_failed_travel_action_stays_put(make_app: MakeApp) -> None:
    travel = {"destination_id": "old-mill", "companions": []}
    intent = scripts.dumps(
        {
            "reason": "Over the fence.",
            "type": "plausible",
            "minutes": 0,
            "travel": travel,
            "check": scripts.check(difficulty="legendary"),
        }
    )
    app, http, cid, _ = await started(make_app, scripts.turn("You slip and fall back.", intent))
    turn, _ = await play(http, cid, "I climb the fence towards the mill.")
    assert not Degree(turn["outcome"]).success
    assert state(app, cid).actors["player"].location_id == "village-green"


@pytest.mark.feature("FP-012")
async def test_the_story_carries_the_player_off_and_takes_the_equipped_staff(
    make_app: MakeApp,
) -> None:
    """Dragged to the neighbouring mill (not generated yet) by Tam, who keeps the staff: the
    player really is there afterwards, the mill is a full place, the staff is gone."""
    robbed = {
        "type": "transfer",
        "from_actor_id": "player",
        "to_actor_id": "old-tam",
        "thing_id": "walking-staff",
    }
    carried = {"type": "player_moved", "location_id": "old-mill", "companion_ids": ["old-tam"]}
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "Tam wrenches the staff from your hands and drags you off to the mill.",
            scripts.intent("trivial", minutes=10),
            scripts.changes(robbed, carried),
        ),
        {"generation": [scripts.dumps(scripts.details("Mill Keeper"))]},
    )
    equipped = await http.post(
        f"{API}/campaigns/{cid}/player/equip", json={"item_id": "walking-staff"}
    )
    assert equipped.status_code == 200, equipped.text
    turn, _ = await play(http, cid, "I wait by the well.")
    assert turn["status"] == "completed", turn
    assert turn["rejected"] == []
    after = state(app, cid)
    player = after.actors["player"]
    assert player.location_id == "old-mill" and player.previous_location_id == "village-green"
    assert not after.locations["old-mill"].is_stub and after.locations["old-mill"].visited
    assert after.actors["old-tam"].location_id == "old-mill"
    assert "walking-staff" not in player.inventory and "walking-staff" not in player.gear.values()
    assert after.actors["old-tam"].inventory.get("walking-staff") == 1
    fake.assert_consumed()


async def test_a_companion_must_be_here(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    s = state(app, cid)
    exit_id = next(e.id for e in s.exits.values() if e.from_location_id == "village-green")
    for companion in ("ghost", "player"):
        response = await http.post(
            f"{API}/campaigns/{cid}/move", json={"exit_id": exit_id, "companion_ids": [companion]}
        )
        assert response.status_code == 422


@pytest.mark.feature("FP-021")
async def test_the_world_follows_the_prose_the_player_read_not_its_rewrite(
    make_app: MakeApp,
) -> None:
    """The slop rewrite only changes wording: the extraction reads the streamed original, the
    history keeps the rewrite (a rewrite that loses the key cannot lose the key)."""
    original = "The merchant hands you a brass key. The harmonic resonance hummed."
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            original,
            scripts.intent(),
            scripts.changes({"type": "item_appear", "name": "Brass Key"}),
        ),
        {"slop": ["The merchant nods."]},  # a careless rewrite
    )
    turn, _ = await play(http, cid, "I ask for the key.")
    assert turn["status"] == "completed", turn["error"]
    extraction = [r for r in fake.requests if r.purpose == "extraction"][-1]
    assert original in extraction.messages[-1].content
    after = state(app, cid)
    assert "Brass Key" in {t.name for t in after.things.values()}
    assert [h.content for h in after.history if h.kind == "player-action"][-1] == (
        "The merchant nods."
    )


@pytest.mark.feature("FP-089")
async def test_a_character_the_story_introduces_never_keeps_a_banned_name(
    make_app: MakeApp,
) -> None:
    """Legacy `ensureNpcByName` renamed banned names: up to three repairs here; if the model
    insists, the character is dropped as a rejected change and the turn still completes."""
    elara = scripts.changes({"type": "npc_appear", "name": "Elara"})
    mira = scripts.changes({"type": "npc_appear", "name": "Mirelle Thatch"})
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("A stranger steps in.", scripts.intent(), elara),
        {"extraction": [mira]},
        scripts.turn("Another stranger.", scripts.intent(), elara),
        {"extraction": [elara] * 3},
    )
    turn, _ = await play(http, cid, "I look up.")
    assert "banned word 'Elara'" in fake.requests[-1].messages[-1].content  # repaired
    names = {a.name for a in state(app, cid).actors.values()}
    assert "Mirelle Thatch" in names and "Elara" not in names
    turn, _ = await play(http, cid, "I look up again.", "t2")
    assert turn["status"] == "completed", turn["error"]
    assert [(r["change"]["type"], r["code"]) for r in turn["rejected"]] == [
        ("npc_appear", "banned_name")
    ]
    assert "Elara" not in {a.name for a in state(app, cid).actors.values()}
    fake.assert_consumed()


@pytest.mark.feature("FP-140")
async def test_recent_turns_list_finished_turns_oldest_first(make_app: MakeApp) -> None:
    """S50: the story log shows the roll card of turns played before the page opened."""
    _, http, cid, _ = await started(
        make_app,
        scripts.turn("You find tracks.", scripts.intent("plausible", check=scripts.check())),
        scripts.turn("You rest.", scripts.intent("trivial")),
    )
    await play(http, cid, "I look for tracks.", "t1")
    await play(http, cid, "I rest a while.", "t2")
    turns = (await http.get(f"{API}/campaigns/{cid}/turns")).json()
    assert [(t["id"], t["status"]) for t in turns] == [("t1", "completed"), ("t2", "completed")]
    assert turns[0]["roll"] is not None and turns[0]["narration"] == "You find tracks."
    # the story log links a turn to its narration by entry id, not by (possibly repeated) text
    history = (await http.get(f"{API}/campaigns/{cid}/history")).json()
    told = {h["id"]: h["content"] for h in history if h["kind"] == "player-action"}
    assert [told[t["entry_id"]] for t in turns] == ["You find tracks.", "You rest."]
    latest = (await http.get(f"{API}/campaigns/{cid}/turns?limit=1")).json()
    assert [t["id"] for t in latest] == ["t2"]
    assert (await http.get(f"{API}/campaigns/{cid}/turns?limit=0")).status_code == 422
    assert (await http.get(f"{API}/campaigns/nowhere/turns")).status_code == 404


@pytest.mark.feature("FP-003")
async def test_an_opposed_roll_shows_what_beats_the_opponents_total(make_app: MakeApp) -> None:
    check = scripts.check(
        skill="Persuasion", attribute="charisma", difficulty=None, opposed={"opponent": "Old Tam"}
    )
    app, http, cid, _ = await started(
        make_app, scripts.turn("Old Tam shrugs.", scripts.intent("plausible", 2, check))
    )
    turn, events = await play(http, cid, "I talk Old Tam into lending me his boat.")
    rolled = next(d for e, d in events if e == "roll")
    result = turn["roll"]["result"]
    assert rolled["dc"] is None and rolled["opponent_total"] == result["opponent_total"]
    # a tie goes to the actor: the least total for a success is the opponent's own
    assert rolled["grades"][0] == {
        "degree": "barely_succeeded",
        "total": result["opponent_total"],
        "die_at_least": None,
    }
