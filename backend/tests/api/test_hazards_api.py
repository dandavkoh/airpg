"""Explicit search (HIDE-2/HIDE-3), hostile arrivals on return (FP-073, BUG-10) and a vehicle
trip through turns (TIME-5) over HTTP."""

from typing import Any

import pytest
from fastapi import FastAPI

from app.application.campaign_service import CampaignService
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.world.exits import Exit
from app.domain.world.location import GenerationHints, Location, VehicleInfo
from tests import scripts
from tests.api.test_game_master import gm
from tests.api.test_turns import API, MakeApp, play, started, state
from tests.integration.test_hazards import _seed_below

pytestmark = pytest.mark.anyio


def edit(app: FastAPI, cid: str, change: Any) -> None:
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    change(s)
    service.repo.save(cid, GameState.model_validate(s.model_dump()), campaign.version)


HIDER_SEED = 1


def search() -> str:
    return scripts.dumps(
        {"reason": "Searching.", "type": "plausible", "minutes": 5, "search": True}
    )


@pytest.mark.feature("FP-052")
@pytest.mark.parametrize(("die", "found"), [(20, True), (1, False)])
async def test_hide2_hide3_an_explicit_search_rolls_against_the_hidden(
    make_app: MakeApp, die: int, found: bool
) -> None:
    app, http, cid, _ = await started(make_app, scripts.turn("You search the green.", search()))
    await gm(http, cid)

    def hide(s: GameState) -> None:
        s.actors["old-tam"].hidden_from_player = True
        s.rng = Rng(state=HIDER_SEED)  # Old Tam's own roll stays mid-range, whatever came before

    edit(app, cid, hide)
    turn, events = await play(http, cid, f"<{die}> I search the green for anyone hiding.")
    assert turn["roll"]["result"]["die"] == die and turn["roll"]["result"]["dc"] is None
    # the live roll does not give the hidden away: no opposing total, no steps to beat
    rolled = next(d for e, d in events if e == "roll")
    assert rolled["opponent_total"] is None and rolled["grades"] == []
    assert turn["roll"]["opponent_id"] == ("old-tam" if found else None)  # no name on failure
    assert state(app, cid).actors["old-tam"].hidden_from_player is not found
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert ("old-tam" in [a["id"] for a in scene["present"]]) is found


@pytest.mark.feature("FP-073")
async def test_hostiles_wait_at_a_dangerous_place_the_player_returns_to(
    make_app: MakeApp,
) -> None:
    bandit = {"name": "Road Bandit", "description": "Masked.", "is_hostile": False}
    app, http, cid, fake = await started(
        make_app,
        {
            "generation": [
                scripts.dumps(scripts.details()),
                scripts.dumps({"npcs": [bandit, bandit]}),
            ]
        },
    )
    s = state(app, cid)
    to_mill = next(e.id for e in s.exits.values() if e.to_location_id == "old-mill")
    assert (
        await http.post(f"{API}/campaigns/{cid}/move", json={"exit_id": to_mill})
    ).status_code == 200

    def away(s: GameState) -> None:
        green = s.locations["village-green"]
        green.danger_level, green.generation_hints = 5, GenerationHints(hostiles=1)
        s.time = s.time.plus(10 * 1440)
        s.rng = _seed_below(0.5)

    edit(app, cid, away)
    back = next(
        e.id
        for e in state(app, cid).exits.values()
        if (e.from_location_id, e.to_location_id) == ("old-mill", "village-green")
    )
    moved = await http.post(f"{API}/campaigns/{cid}/move", json={"exit_id": back})
    assert moved.status_code == 200, moved.text
    after = state(app, cid)
    bandits = [a for a in after.actors.values() if a.name == "Road Bandit"]
    assert len(bandits) == 1 and bandits[0].is_hostile  # capped to the free room, made hostile
    assert [h.kind for h in after.history].count("hostile-arrival") == 1
    request = [r for r in fake.requests if r.purpose == "generation"][-1]
    assert "up to 1 of them" in request.messages[0].content


@pytest.mark.feature("FP-068")
async def test_time5_a_trip_started_in_a_turn_ends_with_the_turn_that_crosses_its_eta(
    make_app: MakeApp,
) -> None:
    depart = {
        "type": "vehicle_departs",
        "vehicle_id": "ferry",
        "destination_id": "river-dock",
        "travel_minutes": 30,
    }
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("The ferry casts off.", scripts.intent(minutes=1), scripts.changes(depart)),
        scripts.turn("The ferry bumps the dock.", scripts.intent(minutes=40)),
    )

    def ferry(s: GameState) -> None:
        s.locations["ferry"] = Location(
            id="ferry",
            name="Ferry",
            region_id=s.locations["village-green"].region_id,
            vehicle=VehicleInfo(
                destination_ids=["river-dock", "village-green"],
                current_destination_id="village-green",
                exit_id="ferry-out",
            ),
        )
        s.exits["ferry-out"] = Exit(
            id="ferry-out", from_location_id="ferry", to_location_id="village-green", name="Green"
        )
        s.exits["ferry-in"] = Exit(
            id="ferry-in", from_location_id="village-green", to_location_id="ferry", name="Ferry"
        )
        s.actors["player"].location_id = "ferry"

    edit(app, cid, ferry)
    first, _ = await play(http, cid, "I tell the ferryman to cast off.", "t1")
    assert [a["change"]["type"] for a in first["applied"]] == ["vehicle_departs", "time_passed"]
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert scene["exits"] == [] and scene["location"]["vehicle"]["arrival"] is not None
    await play(http, cid, "I wait at the rail.", "t2")
    after = state(app, cid)
    assert after.locations["ferry"].vehicle.current_destination_id == "river-dock"
    assert [h.kind for h in after.history].count("vehicle-arrived") == 1
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert [e["to_location_id"] for e in scene["exits"]] == ["river-dock"]
