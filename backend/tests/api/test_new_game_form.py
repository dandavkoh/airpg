"""What the new-game form needs from the backend (S18, F3): the display theme of a world
profile (NF-15), point pools and bounds before a campaign exists (FP-047, BUG-07) and rule
errors that name their field (422 → field errors)."""

import asyncio
import contextlib
import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai.fake import FakeGateway
from app.ai.gateway import TextRequest, TextResult
from tests import scripts

pytestmark = pytest.mark.anyio
API = "/api/v1"
MakeApp = Callable[..., FastAPI]


def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def own_profile(http: AsyncClient, **changes: Any) -> Any:
    copy = (await http.get(f"{API}/world-profiles/salvage-station")).json()
    copy.pop("builtin")
    copy["profile"] |= {"id": "my-station", "name": "My Station"} | changes
    return await http.post(f"{API}/world-profiles", json=copy)


@pytest.mark.feature("NF-15")
async def test_shipped_profiles_name_their_display_theme(make_app: MakeApp) -> None:
    body = (await client(make_app()).get(f"{API}/world-profiles")).json()
    themes = {p["profile"]["id"]: p["profile"]["ui_theme"] for p in body["profiles"]}
    assert themes == {"frontier-fantasy": "fantasy", "salvage-station": "cyberpunk"}


@pytest.mark.feature("NF-15")
async def test_the_display_theme_is_optional_and_only_its_format_is_checked(
    make_app: MakeApp,
) -> None:
    http = client(make_app())
    assert (await own_profile(http, ui_theme="Neon Noir")).status_code == 422
    created = await own_profile(http, ui_theme="not-registered-anywhere")
    assert created.status_code == 201  # the backend knows no theme list
    copy = (await http.get(f"{API}/world-profiles/my-station")).json()
    copy.pop("builtin")
    del copy["profile"]["ui_theme"]
    updated = await http.put(f"{API}/world-profiles/my-station", json=copy)
    assert updated.status_code == 200 and updated.json()["profile"]["ui_theme"] is None


@pytest.mark.feature("FP-047")
async def test_the_character_check_shows_pools_bounds_and_the_defaults(make_app: MakeApp) -> None:
    http = client(make_app())
    response = await http.post(
        f"{API}/world-profiles/frontier-fantasy/character-check",
        json={"name": "Ash", "attributes": {"dexterity": 13}, "skills": {"survival": 3}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["level"] == 1
    assert body["points"]["attribute_remaining"] == 1
    assert body["points"]["skill_remaining"] == 3
    attributes = {a["id"]: a for a in body["attributes"]}
    assert attributes["dexterity"] | {"description": ""} == {
        "id": "dexterity",
        "label": "Dexterity",
        "abbreviation": "DEX",
        "description": "",
        "value": 13,
        "default": 10,
    }
    assert {s["id"]: s["value"] for s in body["skills"]}["survival"] == 3
    assert (body["min_attribute"], body["min_skill"]) == (1, 0)


@pytest.mark.feature("BUG-07")
async def test_lowering_one_attribute_pays_for_raising_another_in_any_order(
    make_app: MakeApp,
) -> None:
    """Regression: points were spent in request order, so a raise listed before the lowering
    that paid for it was refused."""
    http = client(make_app())
    response = await http.post(
        f"{API}/world-profiles/frontier-fantasy/character-check",
        json={"name": "Ash", "attributes": {"strength": 15, "charisma": 9}},
    )
    assert response.status_code == 200, response.text
    assert response.json()["points"]["attribute_remaining"] == 0


@pytest.mark.feature("FP-047")
@pytest.mark.parametrize(
    ("character", "loc", "kind"),
    [
        ({"attributes": {"strength": 16}}, ["body", "attributes", "strength"], "not_enough_points"),
        (
            {"attributes": {"strength": 0}},
            ["body", "attributes", "strength"],
            "attribute_out_of_range",
        ),
        ({"attributes": {"beauty": 12}}, ["body", "attributes", "beauty"], "unknown_attribute"),
        ({"skills": {"juggling": 2}}, ["body", "skills", "juggling"], "unknown_skill"),
    ],
)
async def test_a_rule_error_of_the_check_names_its_field(
    make_app: MakeApp, character: dict[str, Any], loc: list[str], kind: str
) -> None:
    http = client(make_app())
    response = await http.post(
        f"{API}/world-profiles/frontier-fantasy/character-check",
        json={"name": "Ash"} | character,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_action"
    assert [(e["loc"], e["type"]) for e in body["errors"]] == [(loc, kind)]


async def test_the_character_check_of_an_unknown_profile_is_404(make_app: MakeApp) -> None:
    response = await client(make_app()).post(
        f"{API}/world-profiles/nowhere/character-check", json={"name": "Ash"}
    )
    assert response.status_code == 404


@pytest.mark.feature("FP-047")
async def test_a_new_game_with_too_many_points_names_the_field(make_app: MakeApp) -> None:
    fake = FakeGateway({})
    http = client(make_app(gateway=fake))
    character = {"name": "Ash", "skills": {"survival": 9}}
    response = await http.post(
        f"{API}/campaigns", json=scripts.NEW_GAME_REQUEST | {"character": character}
    )
    assert response.status_code == 422
    assert [(e["loc"], e["type"]) for e in response.json()["errors"]] == [
        (["body", "character", "skills", "survival"], "not_enough_points")
    ]
    assert fake.requests == []


async def test_schema_errors_carry_their_type_for_translation(make_app: MakeApp) -> None:
    body = scripts.NEW_GAME_REQUEST | {"name": ""}
    response = await client(make_app()).post(f"{API}/campaigns", json=body)
    assert response.status_code == 422
    assert response.json()["errors"] == [
        {
            "loc": ["body", "name"],
            "msg": "String should have at least 1 character",
            "type": "string_too_short",
        }
    ]


class Waiting(FakeGateway):
    """Answers like the fake, but while `armed` each text call first waits until `go` is set."""

    def __init__(self, script: dict[str, list[str]]) -> None:
        super().__init__(script)
        self.go = asyncio.Event()
        self.waiting = asyncio.Event()
        self.armed = True

    async def complete_text(self, req: TextRequest) -> TextResult:
        if self.armed:
            self.waiting.set()
            await self.go.wait()
        return await super().complete_text(req)


async def post_and_leave(app: FastAPI, path: str, body: Any, started: asyncio.Event) -> None:
    """POSTs `body` over raw ASGI and leaves (`http.disconnect`) once `started` is set, like a
    browser whose fetch was aborted."""
    raw = json.dumps(body).encode()
    left = asyncio.Event()
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if not sent:
            sent.append({})
            return {"type": "http.request", "body": raw, "more_body": False}
        await left.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "server": ("test", 80),
        "client": ("127.0.0.1", 5000),
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json"), (b"host", b"test")],
    }
    request = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(started.wait(), 5)
    left.set()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.wait_for(request, 5)


@pytest.mark.feature("TI-14")
async def test_a_new_game_whose_client_left_is_cancelled_and_stores_nothing(
    make_app: MakeApp,
) -> None:
    """Aborting the form closes the request; the generation must stop, not finish unseen."""
    fake = Waiting(scripts.new_game_answers())
    app = make_app(gateway=fake)
    await post_and_leave(app, f"{API}/campaigns", scripts.NEW_GAME_REQUEST, fake.waiting)
    fake.go.set()  # a generation that kept running would now finish and store the campaign
    await asyncio.sleep(0.1)
    assert len(fake.requests) <= 1
    assert (await client(app).get(f"{API}/campaigns")).json() == []
