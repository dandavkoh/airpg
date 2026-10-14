"""Calendar and weather over the API (FP-070, FP-071)."""

import pytest

from app.ai.fake import FakeGateway
from app.domain.content import default_calendar
from tests import scripts
from tests.api.test_campaigns import API, MakeApp, client, new_game, state
from tests.api.test_game_master import gm

pytestmark = pytest.mark.anyio


@pytest.mark.feature("FP-070")
@pytest.mark.feature("FP-071")
async def test_scene_and_calendar_show_date_indices_and_local_weather(make_app: MakeApp) -> None:
    app, http, cid = await new_game(make_app)
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    region = state(app, cid).regions["millbrook-hamlet"]
    assert region.weather_state is not None
    assert scene["weather"] == {
        "exposure": "exposed",
        "weather": region.weather_state.model_dump(),
        "region_id": "millbrook-hamlet",
    }
    calendar = (await http.get(f"{API}/campaigns/{cid}/calendar")).json()
    assert calendar["calendar"]["months"][0]["name"] == "January"
    assert calendar["clock"]["date"] == scene["clock"]["date"]


@pytest.mark.feature("FP-070")
async def test_default_and_generated_calendars(make_app: MakeApp) -> None:
    gregorian = default_calendar().model_dump(mode="json")
    broken = gregorian | {"months": [{"name": "Only", "days": 30, "season": 9}]}
    fake = FakeGateway({"generation": [scripts.dumps(broken), scripts.dumps(gregorian)]})
    http = client(make_app(gateway=fake))
    assert (await http.get(f"{API}/world-profiles/calendar/default")).json() == gregorian
    world = {"id": "moon", "name": "Moon Colony", "language": "de"}
    response = await http.post(f"{API}/world-profiles/calendar/generate", json=world)
    assert response.status_code == 200, response.text
    assert response.json() == gregorian
    assert "unknown season" in fake.requests[1].messages[-1].content  # repaired once
    assert "Moon Colony" in fake.requests[0].messages[0].content


@pytest.mark.feature("FP-070")
async def test_the_game_master_replaces_the_calendar_while_dates_and_weather_stay_valid(
    make_app: MakeApp,
) -> None:
    """B8-02 (legacy PUT /api/calendar): the same day under new names; a calendar that drops
    a season the weather or a routine relies on is 422, without game master mode 403."""
    app, http, cid = await new_game(make_app)
    url = f"{API}/campaigns/{cid}/calendar"
    gregorian = default_calendar().model_dump(mode="json")
    renamed = gregorian | {
        "months": [m | {"name": f"Mond {i + 1}"} for i, m in enumerate(gregorian["months"])]
    }
    assert (await http.put(url, json=renamed)).status_code == 403
    await gm(http, cid)
    no_winter = renamed | {"seasons": gregorian["seasons"][1:]}
    no_winter["months"] = [m | {"season": max(0, m["season"] - 1)} for m in renamed["months"]]
    before = state(app, cid)
    refused = await http.put(url, json=no_winter)
    assert refused.status_code == 422, refused.text
    assert state(app, cid) == before
    response = await http.put(url, json=renamed)
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["calendar"]["months"][0]["name"] == "Mond 1"
    assert view["clock"]["date"] == (await http.get(url)).json()["clock"]["date"]
    assert state(app, cid).time == before.time
