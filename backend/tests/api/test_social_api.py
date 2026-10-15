"""Party, factions and standings over the API (FP-041, FP-046, FP-092)."""

import pytest

from app.ai.fake import FakeGateway
from tests import scripts
from tests.api.test_campaigns import API, MakeApp, client, new_game, state

pytestmark = pytest.mark.anyio


@pytest.mark.feature("FP-041")
async def test_party_members_join_and_leave(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    base = f"{API}/campaigns/{cid}/party"
    joined = await http.post(base, json={"actor_id": "hedda-brook"})
    assert joined.status_code == 200 and [a["id"] for a in joined.json()] == ["hedda-brook"]
    again = await http.post(base, json={"actor_id": "hedda-brook"})
    assert again.status_code == 422 and "already_member" in again.json()["detail"]
    assert (await http.post(base, json={"actor_id": "player"})).status_code == 422
    left = await http.delete(f"{base}/hedda-brook")
    assert left.json() == [] and state(app, cid).actors["hedda-brook"].was_ever_in_party


@pytest.mark.feature("FP-092")
@pytest.mark.feature("FP-046")
async def test_factions_crud_and_standing(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    base = f"{API}/campaigns/{cid}/factions"
    ferry = {
        "id": "ferrymen",
        "name": "Ferrymen",
        "relations": {"valley-wardens": {"status": "rival"}},
    }
    assert (await http.post(base, json=ferry)).status_code == 201
    assert (await http.post(base, json=ferry)).status_code == 422  # duplicate id
    ghost = ferry | {"id": "ghosts", "relations": {"nobody": {"status": "allied"}}}
    assert (await http.post(base, json=ghost)).status_code == 422  # unknown relation
    updated = await http.put(f"{base}/ferrymen", json=ferry | {"violence_level": 3})
    assert updated.json()["violence_level"] == 3
    standing = await http.put(
        f"{API}/campaigns/{cid}/player/factions/ferrymen/standing", json={"value": -12}
    )
    assert standing.json()["faction_standings"]["ferrymen"] == -12
    used = await http.delete(f"{base}/ferrymen")  # the player's standing refers to it
    assert used.status_code == 422
    assert (await http.delete(f"{base}/valley-wardens")).status_code == 422  # NPCs belong
    names = [f["id"] for f in (await http.get(base)).json()]
    assert names == ["valley-wardens", "river-guild", "ferrymen"]


@pytest.mark.feature("FP-046")
@pytest.mark.feature("FP-092")
async def test_a_new_game_brings_new_factions_and_starting_standings(make_app: MakeApp) -> None:
    factions = {
        "factions": [
            {
                "name": "Mill Guild",
                "short_description": "Millers and carters.",
                "relations": [{"faction": "Valley Wardens", "status": "friendly"}],
            }
        ]
    }
    kit = scripts.START_KIT | {
        "faction_standings": [
            {"faction": "Valley Wardens", "reputation": 10},
            {"faction": "Mill Guild", "reputation": -5},
        ]
    }
    answers = scripts.new_game_answers()
    answers["generation"][1] = scripts.dumps(kit)
    answers["generation"].insert(0, scripts.dumps(factions))  # part 1: only with new factions
    app = make_app(gateway=FakeGateway(answers))
    http = client(app)
    shipped = (await http.get(f"{API}/world-profiles/frontier-fantasy")).json()
    shipped.pop("builtin")
    shipped["profile"] |= {"id": "busy-valley", "default_faction_count": 3}  # 2 exist
    assert (await http.post(f"{API}/world-profiles", json=shipped)).status_code == 201
    body = scripts.NEW_GAME_REQUEST | {"world_profile_id": "busy-valley"}
    response = await http.post(f"{API}/campaigns", json=body)
    assert response.status_code == 201, response.text
    s = state(app, response.json()["campaign"]["id"])
    assert s.factions["mill-guild"].relations["valley-wardens"].status == "friendly"
    assert s.actors["player"].faction_standings == {"valley-wardens": 10, "mill-guild": -5}


@pytest.mark.feature("FP-083")
@pytest.mark.feature("FP-081")
async def test_craft_and_stack_endpoints(make_app: MakeApp) -> None:
    from tests.api.test_turns import started
    from tests.integration.test_crafting import check, result

    crafting = [
        check(difficulty="trivial"),
        result({"name": "Walking Stick", "description": "Shorter."}, consumed=("walking-staff",)),
    ]
    _, http, cid, fake = await started(make_app, {"crafting": crafting})
    base = f"{API}/campaigns/{cid}"
    crafted = await http.post(f"{base}/craft", json={"input_ids": ["walking-staff"]})
    assert crafted.status_code == 200, crafted.text
    assert crafted.json()["created_ids"] == ["walking-stick"]
    dropped = await http.post(
        f"{base}/things/bread-loaf/move",
        json={"target": {"kind": "location", "id": "village-green"}},
    )
    assert any(s["thing"]["id"] == "bread-loaf" for s in dropped.json()["things"])
    bad = await http.post(f"{base}/things/bread-loaf/split", json={"count": 1})
    assert bad.status_code == 422  # a single loaf cannot be split
    assert (await http.get(f"{base}/things/bread-loaf")).json()["thing"]["name"] == "Bread Loaf"
    fake.assert_consumed()


@pytest.mark.feature("FP-084")
async def test_trade_endpoints_and_a_session_in_a_fresh_app(make_app: MakeApp) -> None:
    """BUG-12 over HTTP: a second app on the same data dir still knows the session."""
    from tests.api.test_turns import started
    from tests.integration.test_barter import prices

    offer = prices(buys={"bread-loaf": 1}, sells={}, merchant_currency=30)
    app, http, cid, _ = await started(make_app, {"barter": [offer]})
    base = f"{API}/campaigns/{cid}"
    session = (await http.post(f"{base}/npcs/hedda-brook/trade")).json()
    sid = session["session_id"]
    assert [o["thing"]["id"] for o in session["buys"]] == ["bread-loaf"]
    fresh = client(make_app(gateway=FakeGateway({})))
    assert (await fresh.get(f"{base}/trade/{sid}")).status_code == 200
    done = await fresh.post(
        f"{base}/trade/{sid}/commit", json={"player_items": [{"thing_id": "bread-loaf"}]}
    )
    assert done.status_code == 200, done.text
    assert done.json()["settlement"]["merchant_pays"] == 1
    assert (await fresh.get(f"{base}/trade/{sid}")).status_code == 404
