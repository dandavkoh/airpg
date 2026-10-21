"""Campaign API, new game, movement, snapshots, world profiles (FP-027, FP-047, FP-063,
FP-064, FP-076, FP-100, FP-101, FP-104, NF-06, NF-12) and the legacy cross-region scenarios
REG-1..REG-6 (`legacy/tests/followup_api_playtest/scenarios/cross-region/`)."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai.context import game_state
from app.ai.fake import FakeGateway
from app.ai.gateway import AIUnavailable
from app.application.campaign_service import CampaignService
from app.domain.state import GameState
from tests import scripts

pytestmark = pytest.mark.anyio
API = "/api/v1"
MakeApp = Callable[..., FastAPI]


def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def new_game(make_app: MakeApp, *extra: Any) -> tuple[FastAPI, AsyncClient, str]:
    """A started campaign; `extra` are further `generation` answers for later moves."""
    script = scripts.new_game_answers()
    script["generation"] += list(extra)
    app = make_app(gateway=FakeGateway(script))
    http = client(app)
    response = await http.post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)
    assert response.status_code == 201, response.text
    return app, http, response.json()["campaign"]["id"]


def state(app: FastAPI, campaign_id: str) -> GameState:
    service: CampaignService = app.state.campaigns
    return service.state(campaign_id)


def exit_to(app: FastAPI, campaign_id: str, target: str) -> str:
    s = state(app, campaign_id)
    here = s.actors[s.player_id].location_id
    return next(
        e.id for e in s.exits.values() if (e.from_location_id, e.to_location_id) == (here, target)
    )


async def move(http: AsyncClient, campaign_id: str, exit_id: str) -> Any:
    return await http.post(f"{API}/campaigns/{campaign_id}/move", json={"exit_id": exit_id})


# --- new game ----------------------------------------------------------------------------


@pytest.mark.feature("FP-047")
async def test_new_game_creates_a_campaign_with_player_world_and_intro(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    s = state(app, cid)
    player = s.actors["player"]
    assert (player.name, player.class_name, player.attributes["dexterity"]) == ("Ash", "Ranger", 13)
    assert player.currency == 25 and player.location_id == "village-green"
    assert s.locations["village-green"].visited
    assert s.language == "en" and s.world.id == "frontier-fantasy"
    listed = (await http.get(f"{API}/campaigns")).json()
    assert [c["id"] for c in listed] == [cid]


@pytest.mark.feature("FP-027")
async def test_the_intro_opens_the_history(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    history = (await http.get(f"{API}/campaigns/{cid}/history")).json()
    assert [(h["kind"], h["content"]) for h in history] == [("intro", scripts.INTRO)]


@pytest.mark.feature("NF-12")
async def test_the_campaign_language_can_differ_from_the_profile(make_app: MakeApp) -> None:
    app = make_app(gateway=FakeGateway(scripts.new_game_answers()))
    body = scripts.NEW_GAME_REQUEST | {"language": "de-AT"}
    response = await client(app).post(f"{API}/campaigns", json=body)
    cid = response.json()["campaign"]["id"]
    assert state(app, cid).language == "de-AT"


@pytest.mark.feature("FP-047")
@pytest.mark.parametrize(
    "character",
    [
        {"name": "Ash", "attributes": {"strength": 40}},  # above the attribute pool
        {"name": "Ash", "attributes": {"strength": 0}},  # below the minimum
        {"name": "Ash", "skills": {"made-up-skill": 2}},  # unregistered skill (BUG-06)
    ],
)
async def test_invalid_point_spending_is_rejected_and_nothing_is_stored(
    make_app: MakeApp, character: dict[str, Any]
) -> None:
    fake = FakeGateway({})
    http = client(make_app(gateway=fake))
    body = scripts.NEW_GAME_REQUEST | {"character": character}
    response = await http.post(f"{API}/campaigns", json=body)
    assert response.status_code == 422 and response.json()["code"] == "invalid_action"
    assert (await http.get(f"{API}/campaigns")).json() == [] and fake.requests == []


@pytest.mark.feature("FP-047")
async def test_a_failed_generation_leaves_no_campaign(make_app: MakeApp) -> None:
    script = {"generation": [*scripts.new_game_script()], "narration": [AIUnavailable("x")]}
    http = client(make_app(gateway=FakeGateway(script)))
    response = await http.post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)
    assert response.status_code == 503 and response.json()["code"] == "ai_unavailable"
    assert (await http.get(f"{API}/campaigns")).json() == []


async def test_without_ai_provider_a_new_game_answers_503(make_app: MakeApp) -> None:
    response = await client(make_app()).post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)
    assert response.status_code == 503 and response.json()["code"] == "ai_unavailable"


async def test_unknown_world_profile_is_404(make_app: MakeApp) -> None:
    body = scripts.NEW_GAME_REQUEST | {"world_profile_id": "nowhere"}
    response = await client(make_app(gateway=FakeGateway({}))).post(f"{API}/campaigns", json=body)
    assert response.status_code == 404


# --- campaigns and snapshots (FP-100, FP-101, NF-06) --------------------------------------


@pytest.mark.feature("FP-100")
async def test_rename_and_delete_move_the_campaign_to_the_trash(
    make_app: MakeApp, tmp_path: Any
) -> None:
    app, http, cid = await new_game(make_app)
    renamed = await http.patch(f"{API}/campaigns/{cid}", json={"name": "Renamed"})
    assert renamed.json()["name"] == "Renamed"
    assert (await http.delete(f"{API}/campaigns/{cid}")).status_code == 204
    assert (await http.get(f"{API}/campaigns/{cid}")).status_code == 404
    assert list((tmp_path / "data" / "trash" / "campaigns").iterdir())


@pytest.mark.feature("FP-101")
async def test_snapshot_and_restore_are_reversible(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    snap = (await http.post(f"{API}/campaigns/{cid}/snapshots")).json()
    before = state(app, cid)
    await move(http, cid, exit_to(app, cid, "old-mill"))
    restored = await http.post(f"{API}/campaigns/{cid}/snapshots/{snap['id']}/restore")
    assert restored.status_code == 200
    assert state(app, cid) == before
    reasons = [s["reason"] for s in (await http.get(f"{API}/campaigns/{cid}/snapshots")).json()]
    assert reasons == ["manual", "pre-restore"]


@pytest.mark.feature("FP-101")
async def test_deleting_a_snapshot_moves_it_to_the_trash(make_app: MakeApp, tmp_path: Any) -> None:
    app, http, cid = await new_game(make_app)
    first = (await http.post(f"{API}/campaigns/{cid}/snapshots")).json()
    second = (await http.post(f"{API}/campaigns/{cid}/snapshots")).json()
    before = state(app, cid)
    url = f"{API}/campaigns/{cid}/snapshots/{first['id']}"
    assert (await http.delete(url)).status_code == 204
    left = [s["id"] for s in (await http.get(f"{API}/campaigns/{cid}/snapshots")).json()]
    assert left == [second["id"]]
    assert state(app, cid) == before  # the game itself is untouched
    trashed = tmp_path / "data" / "trash" / "snapshots" / cid / f"{first['id']}.json"
    assert trashed.is_file()
    assert (await http.delete(url)).status_code == 404
    bad = await http.delete(f"{API}/campaigns/{cid}/snapshots/..%2Fstate")
    assert bad.status_code in (404, 422)


async def test_unknown_ids_and_bad_ids_answer_problem_details(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    assert (await http.get(f"{API}/campaigns/{cid}/locations/nowhere")).status_code == 404
    assert (await http.get(f"{API}/campaigns/{cid}/regions/nowhere")).status_code == 404
    bad = await http.get(f"{API}/campaigns/..%2Fetc/scene")
    assert bad.status_code in (404, 422)


# --- movement (FP-063, FP-064) and REG-1..REG-6 ------------------------------------------


@pytest.mark.feature("FP-064")
async def test_reg2_moving_to_a_child_stub_expands_it_in_place(make_app: MakeApp) -> None:
    """REG-2: same id, same region, not a stub, visited; time +travel; one move entry; the
    reciprocal route exists."""
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details("Mill Keeper")))
    before = state(app, cid)
    response = await move(http, cid, exit_to(app, cid, "old-mill"))
    assert response.status_code == 200, response.text
    scene = response.json()
    assert (
        scene["location"]["id"] == "old-mill"
        and scene["location"]["region_id"] == "millbrook-hamlet"
    )
    after = state(app, cid)
    mill = after.locations["old-mill"]
    assert not mill.is_stub and mill.visited and after.actors["player"].location_id == "old-mill"
    assert after.time.total_minutes - before.time.total_minutes == 5
    assert [h.kind for h in after.history[len(before.history) :]] == ["move"]
    back = [
        e
        for e in after.exits.values()
        if (e.from_location_id, e.to_location_id) == ("old-mill", "village-green")
    ]
    assert len(back) == 1 and back[0].travel_minutes == 5
    assert {"village-green", "old-mill"} <= {e["to_location_id"] for e in scene["exits"]} | {
        "old-mill"
    }


@pytest.mark.feature("FP-062")
async def test_reg1_entering_a_pending_region_expands_it_once(make_app: MakeApp) -> None:
    """REG-1: the region is generated once with the stub's id, the player stands at its
    entrance, the child stub stays a stub, membership is unique."""
    app, http, cid = await new_game(
        make_app,
        scripts.dumps(scripts.details()),  # River Dock
        scripts.dumps(scripts.REGION),  # Thornwood
        scripts.dumps(scripts.details("Ranger Holt")),  # its entrance
    )
    await move(http, cid, exit_to(app, cid, "river-dock"))
    entrance = state(app, cid).region_stubs["thornwood"].entrance_stub_id
    before = state(app, cid)
    response = await move(http, cid, exit_to(app, cid, entrance))
    assert response.status_code == 200, response.text
    after = state(app, cid)
    location = response.json()["location"]
    assert (location["id"], location["region_id"], location["is_stub"]) == (
        entrance,
        "thornwood",
        False,
    )
    assert after.regions["thornwood"].name == "Thornwood" and "thornwood" not in after.region_stubs
    camp = after.locations["hunter-s-camp"]
    assert camp.is_stub and camp.region_id == "thornwood"
    region = (await http.get(f"{API}/campaigns/{cid}/regions/thornwood")).json()
    ids = [loc["id"] for loc in region["locations"]]
    assert sorted(ids) == sorted({entrance, "hunter-s-camp"})
    assert after.time.total_minutes - before.time.total_minutes == 30
    assert [h.kind for h in after.history[len(before.history) :]] == ["move"]


@pytest.mark.feature("FP-064")
async def test_reg3_party_members_travel_along_and_others_stay(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["player"].party_member_ids = ["hedda-brook"]
    s.actors["hedda-brook"].was_ever_in_party = True
    service.repo.save(cid, s, campaign.version)
    await move(http, cid, exit_to(app, cid, "old-mill"))
    after = state(app, cid)
    assert after.actors["hedda-brook"].location_id == "old-mill"
    assert after.actors["old-tam"].location_id == "village-green"
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert [a["id"] for a in scene["present"]] == ["hedda-brook"]
    assert after.actors["player"].party_member_ids == ["hedda-brook"]


@pytest.mark.feature("FP-063")
async def test_reg4_a_route_found_in_a_turn_leads_to_a_new_place(make_app: MakeApp) -> None:
    """REG-4 within P0: a discovered route (ProposedChange `new_exit`, tested with the turn
    pipeline) creates a stub and an exit; moving through it expands it and moves once."""
    from app.ai.proposals import apply_changes
    from app.ai.schemas.changes import NewExit

    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    found = NewExit(type="new_exit", name="Aurora Cairn", travel_minutes=3)
    s = apply_changes(s, [found], service.rules).state
    service.repo.save(cid, s, campaign.version)
    response = await move(http, cid, exit_to(app, cid, "aurora-cairn"))
    after = state(app, cid)
    cairn = after.locations["aurora-cairn"]
    assert (
        response.status_code == 200 and not cairn.is_stub and cairn.region_id == "millbrook-hamlet"
    )
    assert sum(loc.name == "Aurora Cairn" for loc in after.locations.values()) == 1
    pairs = {(e.from_location_id, e.to_location_id, e.travel_minutes) for e in after.exits.values()}
    assert {("village-green", "aurora-cairn", 3), ("aurora-cairn", "village-green", 3)} <= pairs


@pytest.mark.feature("FP-064")
async def test_reg5_an_invalid_destination_fails_before_any_mutation(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    service: CampaignService = app.state.campaigns
    before = service.repo.load(cid)
    for exit_id in ["missing-exit", exit_to(app, cid, "old-mill").replace("village", "nowhere")]:
        response = await move(http, cid, exit_id)
        assert response.status_code == 422 and response.json()["code"] == "invalid_action"
    # an exit that does not start at the player's location
    s = before[1]
    elsewhere = next(e.id for e in s.exits.values() if e.from_location_id == "river-dock")
    assert (await move(http, cid, elsewhere)).status_code == 422
    assert service.repo.load(cid) == before


@pytest.mark.feature("FP-062")
async def test_reg5_an_ai_failure_while_expanding_keeps_the_stub_and_the_time(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app, AIUnavailable("down"))
    service: CampaignService = app.state.campaigns
    before = service.repo.load(cid)
    response = await move(http, cid, exit_to(app, cid, "old-mill"))
    assert response.status_code == 503
    assert service.repo.load(cid) == before
    assert before[1].locations["old-mill"].is_stub


@pytest.mark.feature("FP-061")
async def test_reg6_an_expanded_region_survives_save_and_reload(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    await move(http, cid, exit_to(app, cid, "old-mill"))
    before = state(app, cid)
    reloaded_app = make_app(gateway=FakeGateway({}))  # a fresh process on the same data dir
    after = state(reloaded_app, cid)
    assert after == before
    members = [loc.id for loc in after.locations.values() if loc.region_id == "millbrook-hamlet"]
    assert len(members) == len(set(members)) == 3
    assert after.locations["river-dock"].is_stub
    region = (
        await client(reloaded_app).get(f"{API}/campaigns/{cid}/regions/millbrook-hamlet")
    ).json()
    assert sorted(loc["id"] for loc in region["locations"]) == sorted(members)


@pytest.mark.feature("FP-064")
async def test_a_second_writer_gets_409_while_the_campaign_is_busy(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    service: CampaignService = app.state.campaigns
    async with service.exclusive(cid):
        response = await move(http, cid, exit_to(app, cid, "old-mill"))
    assert response.status_code == 409 and response.json()["code"] == "conflict"


# --- world profiles (FP-076, FP-104, NF-13) ------------------------------------------------


@pytest.mark.feature("NF-13")
async def test_two_shipped_world_profiles_are_listed_read_only(make_app: MakeApp) -> None:
    http = client(make_app())
    body = (await http.get(f"{API}/world-profiles")).json()
    shipped = [p["profile"]["id"] for p in body["profiles"] if p["builtin"]]
    assert shipped == ["frontier-fantasy", "salvage-station"]
    assert all(p["profile"]["language"] == "en" for p in body["profiles"])
    assert (await http.delete(f"{API}/world-profiles/frontier-fantasy")).status_code == 409


@pytest.mark.feature("FP-104")
async def test_world_profile_crud_moves_deleted_ones_to_the_trash(
    make_app: MakeApp, tmp_path: Any
) -> None:
    http = client(make_app())
    copy = (await http.get(f"{API}/world-profiles/salvage-station")).json()
    copy["profile"] |= {"id": "my-station", "name": "My Station", "language": "de"}
    copy.pop("builtin")
    created = await http.post(f"{API}/world-profiles", json=copy)
    assert created.status_code == 201 and created.json()["builtin"] is False
    assert (await http.post(f"{API}/world-profiles", json=copy)).status_code == 409
    copy["profile"]["tone"] = "Hopeful."
    updated = await http.put(f"{API}/world-profiles/my-station", json=copy)
    assert updated.json()["profile"]["tone"] == "Hopeful."
    assert (await http.get(f"{API}/world-profiles/my-station")).json()["profile"][
        "language"
    ] == "de"
    assert (await http.delete(f"{API}/world-profiles/my-station")).status_code == 204
    assert (await http.get(f"{API}/world-profiles/my-station")).status_code == 404
    assert list((tmp_path / "data" / "trash" / "world-profiles").iterdir())


@pytest.mark.feature("FP-076")
async def test_a_world_profile_needs_a_valid_language(make_app: MakeApp) -> None:
    http = client(make_app())
    copy = (await http.get(f"{API}/world-profiles/salvage-station")).json()
    copy.pop("builtin")
    copy["profile"] |= {"id": "bad-lang", "language": "Deutsch"}
    assert (await http.post(f"{API}/world-profiles", json=copy)).status_code == 422


@pytest.mark.feature("FP-063")
async def test_manual_exits_are_stored_once_per_direction_and_deleted_in_pairs(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    await move(http, cid, exit_to(app, cid, "old-mill"))  # two settled locations now
    url = f"{API}/campaigns/{cid}/exits"
    body = {"from_location_id": "old-mill", "to_location_id": "village-green", "travel_minutes": 2}
    assert (await http.post(url, json=body)).status_code == 422  # that edge exists already
    created = await http.post(
        url,
        json={
            "from_location_id": "village-green",
            "to_location_id": "river-dock",
            "travel_minutes": 9,
        },
    )
    assert created.status_code == 422  # exists too (from the region plan)
    s = state(app, cid)
    pair = [
        e
        for e in s.exits.values()
        if {e.from_location_id, e.to_location_id} == {"old-mill", "village-green"}
    ]
    assert len(pair) == 2
    assert (await http.delete(f"{url}/{pair[0].id}")).status_code == 204
    after = state(app, cid)
    assert not any(
        {e.from_location_id, e.to_location_id} == {"old-mill", "village-green"}
        for e in after.exits.values()
    )
    again = await http.post(url, json=body | {"name": "Shortcut"})
    assert again.status_code == 201
    names = sorted((e["from_location_id"], e["name"]) for e in again.json())
    assert names == [("old-mill", "Shortcut"), ("village-green", "Old Mill")]
    assert (await http.delete(f"{url}/missing")).status_code == 404


@pytest.mark.feature("FP-063")
async def test_every_manual_way_goes_both_ways(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details()))
    await move(http, cid, exit_to(app, cid, "old-mill"))
    url = f"{API}/campaigns/{cid}/exits"
    pair = next(
        e
        for e in state(app, cid).exits.values()
        if (e.from_location_id, e.to_location_id) == ("old-mill", "village-green")
    )
    assert (await http.delete(f"{url}/{pair.id}")).status_code == 204
    # an old client still asking for a one-way exit gets the way back as well
    body = {"from_location_id": "old-mill", "to_location_id": "village-green", "travel_minutes": 2}
    created = await http.post(url, json=body | {"bidirectional": False})
    assert created.status_code == 201
    assert sorted((e["from_location_id"], e["to_location_id"]) for e in created.json()) == [
        ("old-mill", "village-green"),
        ("village-green", "old-mill"),
    ]
    assert all(e["bidirectional"] for e in created.json())


@pytest.mark.feature("FP-063")
async def test_an_exit_to_a_new_place_makes_a_room_or_a_region_within_this_one(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app, scripts.dumps(scripts.details("Baker Bo")))
    url = f"{API}/campaigns/{cid}/exits"
    origin = {"from_location_id": "village-green", "travel_minutes": 1}
    for wrong in ({}, {"to_location_id": "old-mill", "new_place": {"name": "Bakery"}}):
        assert (await http.post(url, json=origin | wrong)).status_code == 422
    room = await http.post(
        url, json=origin | {"new_place": {"name": "Bakery", "description": "Warm ovens."}}
    )
    assert room.status_code == 201 and len(room.json()) == 1  # back edge when it is generated
    bakery = state(app, cid).locations[room.json()[0]["to_location_id"]]
    assert (
        bakery.is_stub and bakery.region_id == state(app, cid).locations["village-green"].region_id
    )
    inn = await http.post(
        url, json=origin | {"new_place": {"name": "Golden Inn", "kind": "region"}}
    )
    assert inn.status_code == 201
    s = state(app, cid)
    entrance = s.locations[inn.json()[0]["to_location_id"]]
    pending = s.region_stubs[entrance.region_id]
    assert pending.relation == "within"
    assert pending.parent_region_id == s.locations["village-green"].region_id
    world = (await http.get(f"{API}/campaigns/{cid}/map/world")).json()
    node = next(r for r in world["regions"] if r["id"] == pending.id)
    assert node["pending"] and node["parent_region_id"] == pending.parent_region_id
    entered = (await move(http, cid, room.json()[0]["id"])).json()  # generated on the way in
    assert entered["location"]["name"] == "Bakery" and not entered["location"]["is_stub"]
    assert any(e["to_location_id"] == "village-green" for e in entered["exits"])


@pytest.mark.feature("FP-039")
@pytest.mark.feature("FP-061")
async def test_the_scene_shows_the_needs_and_the_regions_around_this_one(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app)
    service: CampaignService = app.state.campaigns
    s = service.state(cid)
    rid = s.locations["village-green"].region_id
    vale = s.regions[rid].model_copy(update={"id": "vale", "name": "The Vale"})
    s.regions["vale"] = vale.model_copy(update={"entrance_location_id": None})
    s.regions[rid].parent_region_id = "vale"
    campaign, _ = service.repo.load(cid)
    service.repo.save(cid, s, campaign.version)
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert scene["region_path"] == [{"id": "vale", "name": "The Vale"}]
    needs = {n["id"]: n for n in scene["needs"]}
    assert {"food", "stamina", "rest", "mana"} <= needs.keys()
    assert all(n["min"] <= n["value"] <= n["max"] for n in needs.values())


@pytest.mark.feature("FP-053")
@pytest.mark.feature("FP-090")
async def test_a_quest_deadline_counts_down_in_the_scene_and_in_the_story_context(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app)
    url = f"{API}/campaigns/{cid}/trackers"
    three_days = {"action": "add", "name": "Save Mira", "kind": "countdown", "minutes": 4320}
    assert (await http.post(url, json={"type": "tracker", **three_days})).status_code == 200
    secret = {"type": "tracker", "action": "add", "name": "Cult Plan", "kind": "count", "value": 1}
    await http.post(url, json=secret | {"hidden_from_player": True})
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert [(t["tracker"]["name"], t["remaining_minutes"]) for t in scene["trackers"]] == [
        ("Save Mira", 4320)
    ]  # the hidden one stays with the story
    s = state(app, cid)
    context = game_state(s)
    assert "Save Mira (countdown): 4320 minutes left" in context
    assert "Cult Plan (count, hidden from the player): 1" in context
    late = s.model_copy(update={"time": s.time.plus(4400)})
    assert "Save Mira (countdown): the deadline passed 80 minutes ago" in game_state(late)


@pytest.mark.feature("NF-13")
async def test_without_character_the_profile_template_is_used(make_app: MakeApp) -> None:
    app = make_app(gateway=FakeGateway(scripts.new_game_answers()))
    body = {k: v for k, v in scripts.NEW_GAME_REQUEST.items() if k != "character"}
    response = await client(app).post(f"{API}/campaigns", json=body)
    player = state(app, response.json()["campaign"]["id"]).actors["player"]
    assert (player.name, player.class_name, player.skills["survival"]) == ("Ash", "Ranger", 2)


@pytest.mark.feature("FP-043")
async def test_the_player_equips_and_unequips_with_the_health_ratio_kept(
    make_app: MakeApp,
) -> None:
    app, http, cid = await new_game(make_app)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.things["walking-staff"].attribute_bonuses = {"constitution": 6}
    s.actors["player"].health = s.actors["player"].health / 2
    service.repo.save(cid, s, campaign.version)
    url = f"{API}/campaigns/{cid}/player"
    before = state(app, cid).actors["player"]
    worn = await http.post(f"{url}/equip", json={"item_id": "walking-staff"})
    assert worn.status_code == 200 and worn.json()["gear"] == {"right-hand": "walking-staff"}
    assert worn.json()["health"] > before.health  # half of a larger maximum
    assert (await http.post(f"{url}/equip", json={"item_id": "bread-loaf"})).status_code == 422
    assert (
        await http.post(f"{url}/equip", json={"item_id": "walking-staff", "slot": "head"})
    ).status_code == 422
    off = await http.post(f"{url}/unequip", json={"item_id": "walking-staff"})
    assert off.json()["gear"] == {} and abs(off.json()["health"] - before.health) < 1e-6
    assert (await http.post(f"{url}/unequip", json={"item_id": "walking-staff"})).status_code == 422


@pytest.mark.feature("NF-12")
@pytest.mark.feature("NF-15")
async def test_the_scene_names_the_narration_language_and_the_display_theme(
    make_app: MakeApp,
) -> None:
    app = make_app(gateway=FakeGateway(scripts.new_game_answers()))
    http = client(app)
    request = scripts.NEW_GAME_REQUEST | {"language": "pt-BR"}
    cid = (await http.post(f"{API}/campaigns", json=request)).json()["campaign"]["id"]
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert scene["language"] == "pt-BR"
    assert scene["ui_theme"] == "fantasy"  # frontier-fantasy's display theme (S18)
