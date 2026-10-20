"""Progress of long generations (TI-14, B8-10): a client names a `progress_id`, follows
`GET /progress/{id}/events` and sees the steps of a new game or of entering unexplored land,
live or replayed, until `done` or `failed`."""

import asyncio
from typing import Any

import pytest

from app.ai.fake import FakeGateway
from app.ai.gateway import AIUnavailable
from tests import scripts
from tests.api.test_campaigns import API, MakeApp, client, exit_to, state
from tests.api.test_new_game_form import Waiting, post_and_leave
from tests.api.test_turns import parse_sse

pytestmark = pytest.mark.anyio


def _steps(body: str) -> list[dict[str, Any]]:
    return [data for event, data in parse_sse(body) if event == "progress"]


@pytest.mark.feature("TI-14")
async def test_a_new_game_and_a_move_into_unexplored_land_report_their_steps(
    make_app: MakeApp,
) -> None:
    script = scripts.new_game_answers()
    script["generation"].append(scripts.dumps(scripts.details("Mill Keeper")))
    app = make_app(gateway=FakeGateway(script | scripts.memories()))
    http = client(app)
    created, follow = await asyncio.gather(
        http.post(f"{API}/campaigns?progress_id=start-1", json=scripts.NEW_GAME_REQUEST),
        http.get(f"{API}/progress/start-1/events"),
    )
    assert created.status_code == 201, created.text
    steps = [(s["step"], s["name"]) for s in _steps(follow.text)]
    assert steps == [
        ("region", ""),
        ("kit", ""),
        ("location", "Village Green"),
        ("intro", ""),
        ("done", ""),
    ]
    replay = await http.get(f"{API}/progress/start-1/events")  # after the end: the same story
    assert _steps(replay.text) == _steps(follow.text)

    cid = created.json()["campaign"]["id"]
    body = {"exit_id": exit_to(app, cid, "old-mill")}
    moved = await http.post(f"{API}/campaigns/{cid}/move?progress_id=walk-1", json=body)
    assert moved.status_code == 200, moved.text
    walk = _steps((await http.get(f"{API}/progress/walk-1/events")).text)
    assert [(s["step"], s["name"]) for s in walk] == [("location", "Old Mill"), ("done", "")]


@pytest.mark.feature("TI-14")
async def test_a_failed_generation_ends_its_progress_with_failed(make_app: MakeApp) -> None:
    app = make_app(gateway=FakeGateway({"generation": [AIUnavailable("fake")]}))
    http = client(app)
    created = await http.post(f"{API}/campaigns?progress_id=start-2", json=scripts.NEW_GAME_REQUEST)
    assert created.status_code == 503
    steps = _steps((await http.get(f"{API}/progress/start-2/events")).text)
    assert [s["step"] for s in steps] == ["region", "failed"]


@pytest.mark.feature("TI-14")
async def test_a_move_whose_client_left_is_cancelled_and_changes_nothing(
    make_app: MakeApp,
) -> None:
    """Aborting a move into unexplored land stops its generation; the player stays put."""
    script = scripts.new_game_answers()
    script["generation"].append(scripts.dumps(scripts.details("Mill Keeper")))
    fake = Waiting(script | scripts.memories())
    fake.armed = False
    app = make_app(gateway=fake)
    http = client(app)
    created = await http.post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)
    cid = created.json()["campaign"]["id"]
    before = state(app, cid)
    fake.armed = True
    path = f"{API}/campaigns/{cid}/move"
    await post_and_leave(app, path, {"exit_id": exit_to(app, cid, "old-mill")}, fake.waiting)
    fake.go.set()  # a generation that kept running would now finish and move the player
    await asyncio.sleep(0.1)
    after = state(app, cid)
    assert after.actors[after.player_id].location_id == before.actors[before.player_id].location_id
    assert after.locations["old-mill"] == before.locations["old-mill"]
