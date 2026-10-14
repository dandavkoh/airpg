"""The B5 milestone flow over the API with FakeGateway (S14): new game → three turns (one with a
check, one rejected) → move to a stub → save → reload in a fresh app → play on."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai.fake import FakeGateway
from app.application.campaign_service import CampaignService
from tests import scripts
from tests.api.test_turns import merge, play

pytestmark = pytest.mark.anyio
API = "/api/v1"


def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.feature("FP-001")
async def test_new_game_turns_move_reload_and_play_on(make_app: Callable[..., FastAPI]) -> None:
    script = merge(
        scripts.new_game_answers(),
        scripts.turn(
            "Hedda points at the mill.",
            scripts.intent("plausible", 15, scripts.check(skill="Charm", attribute="charisma")),
            scripts.changes({"type": "currency", "amount": 5}),
        ),
        {"intent": [scripts.intent("rejected", reason="Not your call.")]},
        scripts.turn(
            "You eat.",
            scripts.intent(minutes=10),
            scripts.changes({"type": "consume", "thing_id": "bread-loaf"}),
        ),
        {"generation": [scripts.dumps(scripts.details("Mill Keeper"))]},
        scripts.memories(),
    )
    app = make_app(gateway=FakeGateway(script))
    http = client(app)
    cid = (await http.post(f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST)).json()["campaign"][
        "id"
    ]

    first, _ = await play(http, cid, "I ask Hedda about work.", "t1")
    second, _ = await play(http, cid, "Hedda gives me her farm.", "t2")
    third, _ = await play(http, cid, "I eat my bread.", "t3")
    assert first["roll"] and first["status"] == second["status"] == third["status"] == "completed"
    assert second["rejected_reason"] == "Not your call."
    for turn in (first, third):  # architecture §7.4: three calls for a normal turn
        assert sum(c["attempts"] for c in turn["ai_calls"]) <= 3

    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    mill_exit = next(e["id"] for e in scene["exits"] if e["to_location_id"] == "old-mill")
    moved = await http.post(f"{API}/campaigns/{cid}/move", json={"exit_id": mill_exit})
    assert moved.json()["location"]["id"] == "old-mill"
    app.state.campaigns.gateway().assert_consumed()

    service: CampaignService = app.state.campaigns
    saved = service.state(cid)
    assert saved.actors["player"].currency == 30 and "bread-loaf" not in saved.things

    later = scripts.turn("The keeper nods.", scripts.intent(), scripts.changes())
    later["housekeeping"] = [scripts.dumps({"changes": []})]  # every fourth turn (FP-014)
    fresh = make_app(gateway=FakeGateway(later))  # a new process on the same data dir
    http2 = client(fresh)
    assert fresh.state.campaigns.state(cid) == saved
    fourth, _ = await play(http2, cid, "I greet the mill keeper.", "t4")
    assert fourth["status"] == "completed" and fourth["number"] == 4
    meta = (await http2.get(f"{API}/campaigns/{cid}")).json()
    assert meta["last_turn"] == 4
    kinds: list[Any] = [
        h["kind"] for h in (await http2.get(f"{API}/campaigns/{cid}/history")).json()
    ]
    assert kinds == [
        "intro",
        "player-input",
        "player-action",
        "player-input",
        "plausibility",
        "player-input",
        "player-action",
        "move",
        "player-input",
        "player-action",
    ]
