"""Lorebooks, story tools, plot notes and world editing over HTTP (FP-075, FP-094, FP-024,
FP-074, FP-161)."""

from typing import Any

import pytest

from tests import scripts
from tests.api.test_game_master import gm
from tests.api.test_hazards_api import edit
from tests.api.test_turns import API, MakeApp, play, started, state

pytestmark = pytest.mark.anyio

LORE = {
    "entries": {
        "0": {"key": ["Hedda"], "content": "Hedda once sailed with pirates."},
        "1": {"key": ["dragon"], "content": "Dragons sleep under the hills."},
    }
}


@pytest.mark.feature("FP-075")
async def test_an_imported_lorebook_feeds_the_prompts_while_enabled(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("Hedda smiles.", scripts.intent()),
        scripts.turn("Hedda nods.", scripts.intent()),
    )
    bad = await http.post(f"{API}/campaigns/{cid}/lorebooks", json={"name": "X", "data": {}})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_action"
    made = await http.post(
        f"{API}/campaigns/{cid}/lorebooks", json={"name": "Valley", "data": LORE}
    )
    assert made.status_code == 201 and made.json()["entries"] == 2
    book_id = made.json()["id"]
    listed = (await http.get(f"{API}/campaigns/{cid}/lorebooks")).json()
    assert [b["id"] for b in listed] == [book_id]
    await play(http, cid, "I greet Hedda.", "t1")
    narration = [r for r in fake.requests if r.purpose == "narration"][-1].messages[0].content
    assert "Hedda once sailed with pirates." in narration and "Dragons" not in narration
    off = await http.put(
        f"{API}/campaigns/{cid}/lorebooks/{book_id}/enabled", json={"enabled": False}
    )
    assert off.json()["enabled"] is False
    await play(http, cid, "I greet Hedda again.", "t2")
    narration = [r for r in fake.requests if r.purpose == "narration"][-1].messages[0].content
    assert "pirates" not in narration
    assert (await http.delete(f"{API}/campaigns/{cid}/lorebooks/{book_id}")).status_code == 204
    assert (await http.get(f"{API}/campaigns/{cid}/lorebooks/{book_id}")).status_code == 404


@pytest.mark.feature("FP-094")
@pytest.mark.parametrize("route", ["story/mysteries", "story/plot"])
async def test_private_story_tools_need_the_game_master_mode(make_app: MakeApp, route: str) -> None:
    app, http, cid, _ = await started(make_app)
    assert (await http.get(f"{API}/campaigns/{cid}/{route}")).status_code == 403
    await gm(http, cid)
    assert (await http.get(f"{API}/campaigns/{cid}/{route}")).status_code == 200


@pytest.mark.feature("FP-094")
@pytest.mark.feature("FP-093")
async def test_story_tools_search_and_page(make_app: MakeApp) -> None:
    mystery = {"type": "mystery", "name": "The Ledger", "text": "Forged.", "thread": "Coins"}
    event = {
        "type": "schedule_event",
        "event": "The bell rings.",
        "location_id": "village-green",
        "in_minutes": 60,
    }
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("Something is off.", scripts.intent(), scripts.changes(mystery, event)),
    )
    await play(http, cid, "I look around.")
    await gm(http, cid)
    found = (
        await http.get(f"{API}/campaigns/{cid}/story/mysteries", params={"q": "ledger"})
    ).json()
    assert [b["name"] for b in found["boxes"]] == ["The Ledger"]
    assert [t["name"] for t in found["threads"]] == ["Coins"]
    none = (await http.get(f"{API}/campaigns/{cid}/story/mysteries", params={"q": "zzz"})).json()
    assert none == {"threads": [], "boxes": []}
    events = (await http.get(f"{API}/campaigns/{cid}/story/scheduled", params={"q": "bell"})).json()
    assert events["total"] == 1 and events["items"][0]["event"] == "The bell rings."
    page = (
        await http.get(f"{API}/campaigns/{cid}/story/scenes", params={"offset": 0, "limit": 1})
    ).json()
    assert page == {"items": [], "total": 0, "offset": 0, "limit": 1}


@pytest.mark.feature("FP-074")
@pytest.mark.parametrize(
    ("method", "route", "body"),
    [
        ("put", "locations/village-green", {"name": "Muddy Green"}),
        ("put", "regions/{rid}", {"danger_modifier": 1}),
        ("delete", "locations/old-mill", None),
    ],
)
async def test_world_editing_needs_the_game_master_mode(
    make_app: MakeApp, method: str, route: str, body: dict[str, Any] | None
) -> None:
    app, http, cid, _ = await started(make_app)
    rid = state(app, cid).locations["village-green"].region_id
    before = state(app, cid)
    refused = await http.request(
        method.upper(), f"{API}/campaigns/{cid}/{route.format(rid=rid)}", json=body
    )
    assert refused.status_code == 403 and refused.json()["code"] == "game_master_mode_required"
    assert state(app, cid) == before


@pytest.mark.feature("FP-074")
async def test_locations_and_regions_are_edited_and_checked(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    await gm(http, cid)
    s = state(app, cid)
    rid = s.locations["village-green"].region_id

    def second_region(s: Any) -> None:
        other = s.regions[rid].model_copy(update={"id": "outskirts", "name": "Outskirts"})
        s.regions["outskirts"] = other.model_copy(update={"entrance_location_id": None})

    edit(app, cid, second_region)
    renamed = await http.put(
        f"{API}/campaigns/{cid}/locations/village-green",
        json={"name": "Muddy Green", "danger_level": 3},
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "Muddy Green"
    for wrong in ({"controlling_faction_id": "ghost"}, {"is_stub": True}, {"region_id": "ghost"}):
        r = await http.put(f"{API}/campaigns/{cid}/locations/village-green", json=wrong)
        assert r.status_code == 422, wrong
    outside = await http.put(
        f"{API}/campaigns/{cid}/regions/outskirts", json={"entrance_location_id": "village-green"}
    )
    assert outside.status_code == 422  # not one of its locations
    moved = await http.put(
        f"{API}/campaigns/{cid}/locations/village-green", json={"region_id": "outskirts"}
    )
    assert moved.status_code == 200
    after = state(app, cid)
    assert after.locations["village-green"].region_id == "outskirts"
    assert after.regions[rid].entrance_location_id is None  # no foreign entrance left behind
    region = await http.put(f"{API}/campaigns/{cid}/regions/outskirts", json={"danger_modifier": 2})
    assert region.json()["danger_modifier"] == 2


@pytest.mark.feature("FP-074")
async def test_a_location_is_deleted_with_its_exits_and_things_but_not_where_someone_is(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(make_app)
    await gm(http, cid)
    url = f"{API}/campaigns/{cid}/locations"
    here = await http.delete(f"{url}/village-green")
    assert here.status_code == 422 and "Ash" in here.json()["detail"]  # the player is there

    def hedda_at_the_mill(s: Any) -> None:
        s.actors["hedda-brook"].location_id = "old-mill"

    edit(app, cid, hedda_at_the_mill)
    occupied = await http.delete(f"{url}/old-mill")
    assert occupied.status_code == 422 and "Hedda Brook" in occupied.json()["detail"]

    def hedda_back_and_the_apple_at_the_dock(s: Any) -> None:
        s.actors["hedda-brook"].location_id = "village-green"
        s.locations["river-dock"].things["apple"] = s.locations["village-green"].things.pop("apple")

    edit(app, cid, hedda_back_and_the_apple_at_the_dock)
    blocked = await http.delete(f"{url}/river-dock")
    assert blocked.status_code == 422 and "Thornwood" in blocked.json()["detail"]  # way in
    entrance = state(app, cid).region_stubs["thornwood"].entrance_stub_id
    assert (await http.delete(f"{url}/{entrance}")).status_code == 204
    assert "thornwood" not in state(app, cid).region_stubs  # the pending region goes with it
    gone = await http.delete(f"{url}/river-dock")
    assert gone.status_code == 204, gone.text
    after = state(app, cid)
    assert "river-dock" not in after.locations and "apple" not in after.things
    assert not any(
        "river-dock" in (e.from_location_id, e.to_location_id) for e in after.exits.values()
    )
    assert (await http.delete(f"{url}/river-dock")).status_code == 404
