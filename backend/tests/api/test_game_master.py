"""Game master mode, tools, prefixes and turn control (FP-005, FP-008, FP-010, FP-017, FP-019,
FP-105, FP-161, FP-162, FP-166, FP-167) with the legacy scenarios ALT-3..ALT-7 and ALT-11
(`scenarios/alternative-prompts/`)."""

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient

from app.application.campaign_service import CampaignService
from app.application.turn_service import Action, parse_action
from tests import scripts
from tests.api.test_turns import API, MakeApp, parse_sse, play, started, state

pytestmark = pytest.mark.anyio


async def gm(http: AsyncClient, cid: str, **changes: Any) -> dict[str, Any]:
    rules = (await http.get(f"{API}/campaigns/{cid}/rules")).json()
    response = await http.put(
        f"{API}/campaigns/{cid}/rules", json=rules | {"game_master_mode": True} | changes
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


async def tool(http: AsyncClient, cid: str, **body: Any) -> Any:
    return await http.post(f"{API}/campaigns/{cid}/admin/commands", json=body)


async def waiting(http: AsyncClient, cid: str, tid: str) -> dict[str, Any]:
    for _ in range(200):
        turn = (await http.get(f"{API}/campaigns/{cid}/turns/{tid}")).json()
        if turn["awaiting"] or turn["status"] != "running":
            return dict(turn)
        await asyncio.sleep(0.01)
    raise AssertionError("the turn never waited")


async def begin(http: AsyncClient, cid: str, text: str, tid: str = "t1") -> None:
    started = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": tid, "text": text}
    )
    assert started.status_code == 202, started.text


# --- the game master gate (403 per route) ---------------------------------------------


GM_TURNS = ["! A dragon lands.", "!! Hedda drops her basket.", "@ Who is here?", "@@ x", "@@@ x"]


@pytest.mark.feature("FP-162")
@pytest.mark.parametrize("text", [*GM_TURNS, "<20> I climb the mill wheel."])
async def test_gm_prefixes_need_the_game_master_mode(make_app: MakeApp, text: str) -> None:
    app, http, cid, _ = await started(make_app)
    before = state(app, cid)
    refused = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": text}
    )
    assert refused.status_code == 403 and refused.json()["code"] == "game_master_mode_required"
    assert state(app, cid) == before


@pytest.mark.feature("FP-162")
@pytest.mark.parametrize(
    "body",
    [
        {"type": "award_xp", "amount": 50},
        {"type": "heal"},
        {"type": "kill", "actor_id": "old-tam"},
        {"type": "incapacitate", "actor_id": "old-tam"},
        {"type": "set_level", "level": 3},
        {"type": "set_need", "bar_id": "food", "value": 10},
        {"type": "refill_needs"},
        {"type": "teleport", "location_id": "river-dock"},
        {"type": "advance_time", "minutes": 60},
        {"type": "import_item", "thing": {"id": "gold-idol", "name": "Gold Idol"}},
        {"type": "set_last_seen", "minutes_ago": 30},
        {"type": "respec_skills"},
        {"type": "respec_abilities"},
    ],
)
async def test_every_admin_tool_needs_the_game_master_mode(
    make_app: MakeApp, body: dict[str, Any]
) -> None:
    app, http, cid, _ = await started(make_app)
    before = state(app, cid)
    refused = await tool(http, cid, **body)
    assert refused.status_code == 403 and refused.json()["code"] == "game_master_mode_required"
    assert state(app, cid) == before


@pytest.mark.feature("FP-161")
async def test_the_npc_list_is_game_master_knowledge(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    assert (await http.get(f"{API}/campaigns/{cid}/admin/npcs")).status_code == 403
    await gm(http, cid)
    npcs = (await http.get(f"{API}/campaigns/{cid}/admin/npcs")).json()
    assert {(n["id"], n["location_id"]) for n in npcs} == {
        ("hedda-brook", "village-green"),
        ("old-tam", "village-green"),
    }


# --- campaign rules (FP-105, FP-167) ---------------------------------------------------


@pytest.mark.feature("FP-105")
async def test_rules_are_kept_per_campaign_and_have_no_secret_fields(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    rules = await gm(http, cid, max_currency_change=5)
    assert rules["game_master_mode"] and rules["max_currency_change"] == 5
    stored = state(app, cid).rules
    assert stored is not None and stored.max_currency_change == 5
    service: CampaignService = app.state.campaigns
    assert service.rules.max_currency_change == 10_000  # app defaults stay
    leaked = await http.put(
        f"{API}/campaigns/{cid}/rules", json=rules | {"api_key": "sk-x", "api_base": "http://x"}
    )
    assert leaked.status_code == 422 and "sk-x" not in leaked.text


@pytest.mark.feature("FP-167")
async def test_rp_mode_turns_off_checks_extraction_npc_turns_and_random_events(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await started(make_app, {"narration": ["You sing by the fire."]})
    await gm(http, cid, game_master_mode=False, rp_mode=True)
    before = state(app, cid)
    turn, _ = await play(http, cid, "I sing a song.")
    assert turn["status"] == "completed" and [c["purpose"] for c in turn["ai_calls"]] == [
        "narration"
    ]
    assert turn["intent"]["reason"] == "RP mode." and turn["npc_turns"] is None
    after = state(app, cid)
    assert after.time == before.time and after.rng == before.rng
    fake.assert_consumed()


# --- admin tools (FP-162) --------------------------------------------------------------


@pytest.mark.feature("FP-162")
async def test_admin_tools_change_the_state_through_validated_commands(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app, {"generation": [scripts.dumps(scripts.details())]})
    await gm(http, cid)
    xp = await tool(http, cid, type="award_xp", amount=250)  # raw, not capped at 100
    assert xp.status_code == 200 and xp.json()["actor"]["level"] > 1
    assert (await tool(http, cid, type="kill", actor_id="player")).status_code == 422
    killed = await tool(http, cid, type="kill", actor_id="old-tam")
    assert killed.json()["actor"]["is_dead"]
    healed = (await tool(http, cid, type="heal", actor_id="old-tam")).json()["actor"]
    assert not healed["is_dead"] and healed["health"] > 1
    assert (await tool(http, cid, type="set_level", level=4)).json()["actor"]["level"] == 4
    need = await tool(http, cid, type="set_need", bar_id="food", value=-50)
    bars = need.json()["actor"]["need_bars"]
    assert bars["food"] == 0  # clamped to the bar
    assert (await tool(http, cid, type="set_need", bar_id="nope", value=1)).status_code == 422
    before = state(app, cid)
    await tool(http, cid, type="advance_time", minutes=90)
    assert state(app, cid).time.total_minutes == before.time.total_minutes + 90
    assert (await tool(http, cid, type="advance_time", minutes=-5)).status_code == 422
    item = await tool(http, cid, type="import_item", thing={"id": "gold-idol", "name": "Gold Idol"})
    assert "gold-idol" in item.json()["actor"]["inventory"]
    dup = await tool(http, cid, type="import_item", thing={"id": "gold-idol", "name": "Gold Idol"})
    assert dup.status_code == 422
    moved = await tool(http, cid, type="teleport", location_id="old-mill")  # a stub: expanded
    assert moved.status_code == 200 and moved.json()["scene"]["location"]["id"] == "old-mill"
    seen = await tool(http, cid, type="set_last_seen", minutes_ago=30)
    assert seen.status_code == 200
    s = state(app, cid)
    assert s.actors["hedda-brook"].last_seen is not None
    assert s.actors["hedda-brook"].last_seen.time.total_minutes == s.time.total_minutes - 30
    kinds = [h.kind for h in s.history]
    assert kinds.count("admin") == 9  # every successful tool, none of the refused ones


@pytest.mark.feature("FP-162")
async def test_refills_and_respecs(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    await gm(http, cid)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["hedda-brook"].need_bars = dict.fromkeys(s.actors["hedda-brook"].need_bars, 1.0)
    s.actors["player"].skills = dict.fromkeys(s.actors["player"].skills, 3)
    service.repo.save(cid, s, campaign.version)
    await tool(http, cid, type="refill_needs")
    hedda = state(app, cid).actors["hedda-brook"]
    assert hedda.need_bars and all(v > 1 for v in hedda.need_bars.values())
    reset = (await tool(http, cid, type="respec_skills")).json()["actor"]
    assert set(reset["skills"].values()) == {1}
    await tool(http, cid, type="respec_abilities")
    selection = (await http.get(f"{API}/campaigns/{cid}/player/ability-selection")).json()
    assert selection["level"] == 1  # the level-1 choice is open again


# --- inline roll controls (FP-005) ------------------------------------------------------


@pytest.mark.feature("FP-005")
async def test_a_die_override_is_used_once_and_only_in_range(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app, scripts.turn("You climb.", scripts.intent("plausible", check=scripts.check()))
    )
    await gm(http, cid)
    out = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t0", "text": "<21> I climb."}
    )
    assert out.status_code == 422 and "die_out_of_range" in out.json()["detail"]
    turn, _ = await play(http, cid, "<1> I climb the mill wheel.")
    assert turn["roll"]["result"]["die"] == 1
    assert "<1>" not in state(app, cid).history[-2].content


@pytest.mark.feature("FP-005")
async def test_alt7_the_player_rolls_their_own_die(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You notice a mark.", scripts.intent("plausible", check=scripts.check())),
    )
    await begin(http, cid, "<f> I inspect the marker for a mason's mark.")
    turn = await waiting(http, cid, "t1")
    assert turn["awaiting"]["kind"] == "roll" and "perception" in turn["awaiting"]["prompt"].lower()
    bad = await http.post(f"{API}/campaigns/{cid}/turns/t1/input", json={"value": "21"})
    assert bad.status_code == 422
    ok = await http.post(f"{API}/campaigns/{cid}/turns/t1/input", json={"value": "20"})
    assert ok.status_code == 200
    events = parse_sse((await http.get(f"{API}/campaigns/{cid}/turns/t1/events")).text)
    assert ("awaiting_input", turn["awaiting"]) in events
    done = (await http.get(f"{API}/campaigns/{cid}/turns/t1")).json()
    assert done["status"] == "completed" and done["roll"]["result"]["die"] == 20
    assert done["awaiting"] is None
    again = await http.post(f"{API}/campaigns/{cid}/turns/t1/input", json={"value": "5"})
    assert again.status_code == 409


# --- cancel (FP-017) ---------------------------------------------------------------------


@pytest.mark.feature("FP-017")
async def test_alt11_cancelling_a_pending_roll_changes_nothing(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(
        make_app,
        {"intent": [scripts.intent("plausible", check=scripts.check())]},
        scripts.turn("You notice a mark.", scripts.intent()),
    )
    before = state(app, cid)
    await begin(http, cid, "<f> I inspect the marker.")
    await waiting(http, cid, "t1")
    cancelled = await http.post(f"{API}/campaigns/{cid}/turns/t1/cancel")
    assert cancelled.status_code == 200
    turn = (await http.get(f"{API}/campaigns/{cid}/turns/t1")).json()
    assert turn["status"] == "failed" and turn["error"]["code"] == "cancelled"
    assert state(app, cid) == before
    assert (await http.post(f"{API}/campaigns/{cid}/turns/t1/cancel")).status_code == 409
    retry, _ = await play(http, cid, "I inspect the marker.", "t2")  # the lock is free again
    assert retry["status"] == "completed"


# --- the AI asks the player (FP-019) -------------------------------------------------------


@pytest.mark.feature("FP-019")
async def test_the_ai_may_ask_the_player_once_before_resolving(make_app: MakeApp) -> None:
    ask = scripts.dumps(
        {"reason": "Unclear.", "type": "trivial", "minutes": 1, "question": "Which hand?"}
    )
    app, http, cid, fake = await started(
        make_app,
        {"intent": [ask, scripts.intent()], "narration": ["You wave."]},
        {"extraction": [scripts.changes()]},
    )
    await begin(http, cid, "I wave.")
    turn = await waiting(http, cid, "t1")
    assert turn["awaiting"] == {"kind": "question", "prompt": "Which hand?"}
    await http.post(f"{API}/campaigns/{cid}/turns/t1/input", json={"value": "The left one."})
    await http.get(f"{API}/campaigns/{cid}/turns/t1/events")
    done = (await http.get(f"{API}/campaigns/{cid}/turns/t1")).json()
    assert done["status"] == "completed"
    intents = [r for r in fake.requests if r.purpose == "intent"]
    assert "the player answered: The left one." in intents[-1].messages[0].content
    assert "The left one." in state(app, cid).history[-2].content


# --- forced events and game master prompts (FP-008, FP-010) ---------------------------------


@pytest.mark.feature("FP-008")
async def test_alt3_a_forced_event_applies_exactly_the_text(make_app: MakeApp) -> None:
    gift = {"type": "item_appear", "name": "Whistle", "actor_id": "player"}
    app, http, cid, fake = await started(make_app, {"extraction": [scripts.changes(gift)]})
    await gm(http, cid)
    before = state(app, cid)
    turn, _ = await play(http, cid, "!! Hedda gives Ash a whistle. No time passes.")
    assert [c["purpose"] for c in turn["ai_calls"]] == ["extraction"] and turn["narration"] == ""
    extraction = fake.requests[-1].messages[0].content
    assert "Hedda gives Ash a whistle. No time passes." in extraction and "!!" not in extraction
    after = state(app, cid)
    assert "whistle" in after.actors["player"].inventory
    assert after.time == before.time and after.history[-1].kind == "forced-event"
    fake.assert_consumed()


@pytest.mark.feature("FP-010")
async def test_alt4_to_alt6_game_master_prompts_and_their_history(make_app: MakeApp) -> None:
    rename = {"type": "description", "target_id": "village-green", "description": "Muddy."}

    def answer(reply: str, *changes: dict[str, Any]) -> str:
        return scripts.dumps({"reply": reply, "changes": list(changes)})

    app, http, cid, fake = await started(
        make_app,
        {
            "generic": [
                answer("Hedda is on the green."),
                answer("Done.", rename),
                answer("Hidden done.", {"type": "currency", "amount": 10**9}),
            ]
        },
    )
    await gm(http, cid)
    asked, _ = await play(http, cid, "@ Where is Hedda?", "t1")
    assert asked["narration"] == "Hedda is on the green."
    assert [h.kind for h in state(app, cid).history[-2:]] == ["generic-prompt", "generic-answer"]
    hidden, _ = await play(http, cid, "@@ Make the green muddy.", "t2")
    assert [a["change"]["type"] for a in hidden["applied"]] == ["description"]
    assert [h.kind for h in state(app, cid).history[-2:]] == ["gm-prompt", "gm-answer"]
    count = len(state(app, cid).history)
    unlogged, _ = await play(http, cid, "@@@ Give me a fortune.", "t3")
    assert [r["code"] for r in unlogged["rejected"]] == ["out_of_range"]  # still bounded
    assert len(state(app, cid).history) == count
    last_prompt = fake.requests[-1].messages[0].content
    assert "Where is Hedda?" in last_prompt and "Make the green muddy." not in last_prompt


# --- export (FP-166) -----------------------------------------------------------------------


@pytest.mark.feature("FP-166")
async def test_the_story_exports_as_json_and_markdown(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app, scripts.turn("You wave back.", scripts.intent()))
    await play(http, cid, "I wave to Hedda.")
    data = (await http.get(f"{API}/campaigns/{cid}/export")).json()
    assert [h["kind"] for h in data["history"]][-2:] == ["player-input", "player-action"]
    md = await http.get(f"{API}/campaigns/{cid}/export", params={"format": "markdown"})
    assert md.headers["content-type"].startswith("text/markdown")
    assert "> I wave to Hedda." in md.text and "You wave back." in md.text
    assert scripts.INTRO in md.text


@pytest.mark.feature("FP-005")
def test_inline_roll_controls_are_stripped_and_other_tags_stay() -> None:
    assert parse_action("<f>  I look <b>closely</b> <7> <3>") == Action(
        "", "I look <b>closely</b>", die=7, ask_roll=True
    )
    assert parse_action("!! <4> x") == Action("!!", "x", die=4)
    assert parse_action("? <4> who?") == Action("?", "<4> who?")


@pytest.mark.feature("FP-162")
@pytest.mark.feature("FP-034")
async def test_prog1_a_game_master_level_up_opens_the_next_ability_choice(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await started(make_app)
    await gm(http, cid)
    before = state(app, cid).actors["player"]
    calls = len(fake.requests)
    up = await tool(http, cid, type="set_level", level=2)
    player = up.json()["actor"]
    assert player["level"] == 2 and player["health"] > before.health  # the ratio is kept
    assert state(app, cid).history[-1].kind == "admin"
    selection = (await http.get(f"{API}/campaigns/{cid}/player/ability-selection")).json()
    assert selection["level"] == 2 and selection["options_ready"] is False
    assert len(fake.requests) == calls  # no options generated, nothing assigned
