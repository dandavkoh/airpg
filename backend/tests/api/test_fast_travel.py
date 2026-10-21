"""Fast travel, favorites and maps (FP-065, FP-066, FP-067, BUG-08) with the legacy scenarios
FAST-1..4 and FAST-7 (`scenarios/fast-travel/`). The fixture world: Village Green, Old Mill and
River Dock, explored and visited by hand; Thornwood is still a pending region."""

from typing import Any

import pytest
from fastapi import FastAPI

from app.application.campaign_service import CampaignService
from app.domain.world.routes import shortest_route
from tests import scripts
from tests.api.test_turns import API, MakeApp, play, started, state

pytestmark = pytest.mark.anyio


def explore(app: FastAPI, cid: str) -> None:
    """Old Mill and River Dock become explored and visited (no generation needed)."""
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    for loc_id in ("old-mill", "river-dock"):
        loc = s.locations[loc_id]
        s.locations[loc_id] = loc.model_copy(
            update={"is_stub": False, "stub": None, "visited": True, "description": "Known."}
        )
    for e in list(s.exits.values()):  # reverse edges the expansion would have added
        if e.to_location_id in ("old-mill", "river-dock") and e.bidirectional:
            back = (e.to_location_id, e.from_location_id)
            if not any((x.from_location_id, x.to_location_id) == back for x in s.exits.values()):
                s.exits[f"{e.id}-back"] = e.model_copy(
                    update={
                        "id": f"{e.id}-back",
                        "from_location_id": back[0],
                        "to_location_id": back[1],
                    }
                )
    service.repo.save(cid, s, campaign.version)


def cut(s: Any, a: str, b: str | None = None) -> None:
    """Removes the exits a→b (b=None: every exit into a); the other direction stays one-way."""
    gone = [
        e
        for e in s.exits.values()
        if (b is not None and (e.from_location_id, e.to_location_id) == (a, b))
        or (b is None and e.to_location_id == a)
    ]
    for e in gone:
        del s.exits[e.id]
        for other in s.exits.values():
            if (other.from_location_id, other.to_location_id) == (
                e.to_location_id,
                e.from_location_id,
            ):
                s.exits[other.id] = other.model_copy(update={"bidirectional": False})


async def world(make_app: MakeApp, *answers: dict[str, list[Any]]) -> Any:
    app, http, cid, fake = await started(make_app, *answers)
    explore(app, cid)
    return app, http, cid, fake


@pytest.mark.feature("FP-065")
async def test_fast1_the_preview_is_the_shortest_route_and_changes_nothing(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await world(make_app)
    before = state(app, cid)
    route = (
        await http.get(
            f"{API}/campaigns/{cid}/fast-travel/preview", params={"destination_id": "river-dock"}
        )
    ).json()
    assert route["travel_minutes"] == 4  # direct: 4 min (via the mill: 5 + 6)
    assert [s["to_location_id"] for s in route["steps"]] == ["river-dock"]
    assert state(app, cid) == before
    s = state(app, cid)
    s.exits = {
        k: e
        for k, e in s.exits.items()
        if (e.from_location_id, e.to_location_id) != ("village-green", "river-dock")
    }
    detour = shortest_route(s, "village-green", "river-dock")
    assert detour is not None and detour.travel_minutes == 11
    assert [st.to_location_id for st in detour.steps] == ["old-mill", "river-dock"]


@pytest.mark.feature("FP-065")
async def test_fast2_travel_takes_the_route_time_and_the_party_comes_once(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await world(make_app, scripts.memories())
    await http.post(f"{API}/campaigns/{cid}/party", json={"actor_id": "hedda-brook"})
    before = state(app, cid)
    moved = await http.post(
        f"{API}/campaigns/{cid}/fast-travel",
        json={"destination_id": "river-dock", "companion_ids": ["old-tam"]},
    )
    assert moved.status_code == 200, moved.text
    after = state(app, cid)
    assert after.time.total_minutes == before.time.total_minutes + 4
    assert {a.id for a in after.actors.values() if a.location_id == "river-dock"} >= {
        "player",
        "hedda-brook",
        "old-tam",
    }
    assert after.actors["player"].party_member_ids == ["hedda-brook"]  # Tam came along, not joined
    assert after.history[-1].kind == "fast-travel"


@pytest.mark.feature("FP-065")
@pytest.mark.feature("FP-054")
async def test_fast3_fast4_travel_prose_names_a_far_place_and_a_companion_by_alias(
    make_app: MakeApp,
) -> None:
    travel = {"destination_id": "river-dock", "companions": ["Tammy"]}
    intent = scripts.dumps(
        {"reason": "Off we go.", "type": "trivial", "minutes": 0, "travel": travel}
    )
    app, http, cid, _ = await world(make_app, scripts.turn("You set out for the dock.", intent))
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    cut(s, "village-green", "river-dock")
    s.actors["old-tam"].aliases = ["Tammy"]
    service.repo.save(cid, s, campaign.version)
    before = state(app, cid)
    turn, _ = await play(http, cid, '"Tammy, walk with me to the dock."')
    assert turn["travel"] == {
        "exit_id": None,
        "destination_id": "river-dock",
        "companion_ids": ["old-tam"],
        "fast_travel": True,
        "travel_minutes": 11,
    }
    after = state(app, cid)  # REG-3: the turn really goes there, the route's time passes
    assert after.actors["player"].location_id == "river-dock"
    assert after.actors["old-tam"].location_id == "river-dock"
    assert after.time.total_minutes - before.time.total_minutes == 11


@pytest.mark.feature("FP-065")
@pytest.mark.feature("BUG-08")
@pytest.mark.parametrize(
    ("destination", "code"),
    [
        ("nowhere", "unknown_reference"),
        ("thornwood-1", "not_visited"),
        ("village-green", "already_here"),
    ],
)
async def test_fast7_bug08_invalid_targets_are_refused_before_any_change(
    make_app: MakeApp, destination: str, code: str
) -> None:
    app, http, cid, _ = await world(make_app)
    s = state(app, cid)
    if destination == "thornwood-1":
        destination = next(loc.id for loc in s.locations.values() if loc.is_stub)
    before = state(app, cid)
    preview = await http.get(
        f"{API}/campaigns/{cid}/fast-travel/preview", params={"destination_id": destination}
    )
    travel = await http.post(
        f"{API}/campaigns/{cid}/fast-travel", json={"destination_id": destination}
    )
    assert preview.status_code == travel.status_code == 422
    assert code in travel.json()["detail"] and state(app, cid) == before


@pytest.mark.feature("BUG-08")
async def test_bug08_no_route_means_no_travel(make_app: MakeApp) -> None:
    app, http, cid, _ = await world(make_app)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    cut(s, "river-dock")
    service.repo.save(cid, s, campaign.version)
    travel = await http.post(
        f"{API}/campaigns/{cid}/fast-travel", json={"destination_id": "river-dock"}
    )
    assert travel.status_code == 422 and "no_route" in travel.json()["detail"]


@pytest.mark.feature("FP-067")
@pytest.mark.feature("FP-066")
async def test_favorites_and_maps(make_app: MakeApp) -> None:
    app, http, cid, _ = await world(make_app)
    fav = await http.put(
        f"{API}/campaigns/{cid}/locations/old-mill/favorite", json={"favorite": True}
    )
    assert fav.json()["favorite"] is True and state(app, cid).locations["old-mill"].favorite
    region = (await http.get(f"{API}/campaigns/{cid}/map/region")).json()
    nodes = {n["id"]: n for n in region["nodes"]}
    assert nodes["village-green"]["here"] and nodes["old-mill"]["favorite"]
    assert any(e["leaves_region"] for e in region["edges"])  # the way to Thornwood
    world_map = (await http.get(f"{API}/campaigns/{cid}/map/world")).json()
    assert {(r["id"], r["pending"]) for r in world_map["regions"]} == {
        ("millbrook-hamlet", False),
        ("thornwood", True),
    }
    assert {"from_id": "millbrook-hamlet", "to_id": "thornwood"} in world_map["links"]
    assert (
        await http.get(f"{API}/campaigns/{cid}/map/region", params={"region_id": "nope"})
    ).status_code == 404
