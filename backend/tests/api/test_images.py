"""Pictures, uploads, item conversion and NPC editing (FP-049, FP-130, FP-131, FP-133,
FP-086, FP-050)."""

import asyncio
import base64
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest

from app.application.images import ImageJob, ImageService
from app.core.errors import AppError
from app.domain.items.thing import Thing, ThingKind
from app.domain.state import GameState
from app.domain.world.clock import clock
from app.domain.world.location import WeatherExposure
from app.persistence.images import MAX_IMAGE_BYTES, ImageStore, sniff
from tests import scripts
from tests.api.test_game_master import gm
from tests.api.test_hazards_api import edit
from tests.api.test_turns import API, MakeApp, play, started, state

pytestmark = pytest.mark.anyio


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(*extra: bytes) -> bytes:
    """A real 1x1 PNG; `extra` chunks go before the image data."""
    header = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    pixels = _chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
    return b"\x89PNG\r\n\x1a\n" + header + b"".join(extra) + pixels + _chunk(b"IEND", b"")


JPEG = b"\xff\xd8\xff\xe0" + b"\x00\x10JFIF\x00" + b"\x00" * 20 + b"\xff\xd9"
GIF = b"GIF89a" + b"\x01\x00\x01\x00\x00\x00\x00" + b"\x3b"
WEBP = b"RIFF" + struct.pack("<I", 12) + b"WEBPVP8 " + b"\x00" * 4


# --- checking image files (FP-131, architecture §12) ---------------------------------------


@pytest.mark.feature("FP-131")
def test_well_formed_images_are_recognized_by_their_bytes() -> None:
    assert [sniff(d) for d in (png(), JPEG, GIF, WEBP)] == [
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
    ]


@pytest.mark.feature("FP-131")
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"hello, not an image",
        png() + b"PK\x03\x04 a zip archive appended",  # polyglot: image + archive
        png(_chunk(b"tEXt", b"Comment\x00<script>alert(1)</script>")),  # markup inside
        b"GIF89a/*" + b"\x00" * 8 + b"*/=1;<html><body>x</body></html>\x3b",  # GIFAR-style
        JPEG + b"trailing",
        png()[:-4] + b"\x00\x00\x00\x00",  # broken CRC
        b"RIFF" + struct.pack("<I", 99) + b"WEBPVP8 ",  # wrong size
        b"<svg xmlns='http://www.w3.org/2000/svg'></svg>",
    ],
)
def test_broken_foreign_and_polyglot_files_are_refused(data: bytes) -> None:
    with pytest.raises(AppError) as refused:
        sniff(data)
    assert refused.value.status == 415


def test_the_store_caps_the_size_and_uses_its_own_ids(tmp_path: Path) -> None:
    store = ImageStore(tmp_path)
    image_id = store.save(png())
    found = store.find(image_id)
    assert found is not None and found[0].read_bytes() == png() and found[1] == "image/png"
    with pytest.raises(AppError) as big:
        store.save(b"\x89PNG" + b"\x00" * MAX_IMAGE_BYTES)
    assert big.value.status == 413


# --- upload over HTTP (FP-131) ---------------------------------------------------------------


async def _upload(
    http: Any,
    cid: str,
    data: bytes,
    kind: str = "actor",
    target: str = "hedda-brook",
    media: str = "image/png",
) -> Any:
    return await http.post(
        f"{API}/campaigns/{cid}/images/upload",
        params={"kind": kind, "id": target},
        content=data,
        headers={"Content-Type": media},
    )


@pytest.mark.feature("FP-131")
async def test_an_uploaded_portrait_is_stored_and_served_safely(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    uploaded = await _upload(http, cid, png())
    assert uploaded.status_code == 201, uploaded.text
    image_id = uploaded.json()["image_id"]
    assert state(app, cid).actors["hedda-brook"].image_id == image_id
    served = await http.get(f"{API}/images/{image_id}")
    assert served.status_code == 200 and served.content == png()
    assert served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert (await http.get(f"{API}/images/img-unknown")).status_code == 404


@pytest.mark.feature("FP-131")
async def test_uploads_that_are_too_big_mislabeled_or_polyglot_are_refused(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(make_app)
    before = state(app, cid)
    too_big = await _upload(http, cid, b"\x89PNG" + b"\x00" * MAX_IMAGE_BYTES)
    assert too_big.status_code == 413 and too_big.json()["code"] == "upload_too_large"
    wrong_type = await _upload(http, cid, png(), media="image/jpeg")
    assert wrong_type.status_code == 415 and wrong_type.json()["code"] == "unsupported_media"
    text = await _upload(http, cid, b"<html>hi</html>", media="text/html")
    assert text.status_code == 415
    polyglot = await _upload(http, cid, png() + b"PK\x03\x04zip")
    assert polyglot.status_code == 415
    ghost = await _upload(http, cid, png(), target="ghost")
    assert ghost.status_code == 404
    assert state(app, cid) == before
    images = Path(app.state.settings.data_dir) / "images"
    assert not images.exists() or not any(images.iterdir())  # nothing was stored


# --- generation (FP-130, FP-049, FP-133) -------------------------------------------------------


@pytest.mark.feature("FP-130")
async def test_without_an_image_provider_pictures_are_cleanly_disabled(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    assert (await http.get(f"{API}/images/status")).json() == {"enabled": False}
    refused = await http.post(
        f"{API}/campaigns/{cid}/images/requests", json={"kind": "actor", "id": "hedda-brook"}
    )
    assert refused.status_code == 503 and refused.json()["code"] == "images_disabled"
    assert (await _upload(http, cid, png())).status_code == 201  # uploads still work


async def _finished(http: Any, cid: str, job_id: str) -> dict[str, Any]:
    for _ in range(200):
        job = (await http.get(f"{API}/campaigns/{cid}/images/jobs/{job_id}")).json()
        if job["status"] in ("done", "failed"):
            return dict(job)
        await asyncio.sleep(0.01)
    raise AssertionError("the image job never finished")


@pytest.mark.feature("FP-049")
@pytest.mark.feature("FP-133")
async def test_a_portrait_is_painted_on_request_from_a_written_prompt(make_app: MakeApp) -> None:
    painted = base64.b64encode(png()).decode()
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("Hedda waves.", scripts.intent()),
        {
            "image_prompt": ["A weathered farmer at dawn.", "A banner."],
            "image": [painted, "aGVsbG8="],
        },
    )
    await play(http, cid, "I wave.")
    assert "image" not in [r.purpose for r in fake.requests]  # never on its own
    assert (await http.get(f"{API}/images/status")).json() == {"enabled": True}
    job = await http.post(
        f"{API}/campaigns/{cid}/images/requests", json={"kind": "actor", "id": "hedda-brook"}
    )
    assert job.status_code == 202 and job.json()["status"] in ("queued", "running")
    done = await _finished(http, cid, job.json()["id"])
    assert done["status"] == "done"
    assert state(app, cid).actors["hedda-brook"].image_id == done["image_id"]
    prompt_request = [r for r in fake.requests if r.purpose == "image_prompt"][-1]
    assert "Hedda Brook" in prompt_request.messages[0].content
    image_call = [r for r in fake.requests if r.purpose == "image"][-1]
    assert image_call.messages[0].content == "A weathered farmer at dawn."
    # the provider sends something that is not an image: the job fails, nothing changes
    region = state(app, cid).locations["village-green"].region_id
    second = await http.post(
        f"{API}/campaigns/{cid}/images/requests", json={"kind": "location", "id": "village-green"}
    )
    failed = await _finished(http, cid, second.json()["id"])
    assert failed["status"] == "failed" and failed["error"] == "unsupported_media"
    assert state(app, cid).locations["village-green"].image_id is None
    jobs = (await http.get(f"{API}/campaigns/{cid}/images/jobs")).json()
    assert [j["status"] for j in jobs] == ["done", "failed"] and region


@pytest.mark.feature("FP-133")
async def test_image_jobs_survive_a_restart_and_running_ones_end_as_interrupted(
    make_app: MakeApp, tmp_path: Path
) -> None:
    """B8-12: the job list lives in DATA_DIR; a job that was running when the process ended
    is `failed` with `interrupted` (it can be requested again), finished ones stay."""
    painted = base64.b64encode(png()).decode()
    app, http, cid, _ = await started(make_app, {"image_prompt": ["A farmer."], "image": [painted]})
    job = await http.post(
        f"{API}/campaigns/{cid}/images/requests", json={"kind": "actor", "id": "hedda-brook"}
    )
    done = await _finished(http, cid, job.json()["id"])
    store = ImageStore(tmp_path / "data")
    stuck = ImageJob.model_validate(
        done | {"id": "job-stuck", "status": "running", "image_id": None}
    )
    store.save_jobs([*store.load_jobs(), stuck.model_dump(mode="json")])
    restarted = ImageService(app.state.campaigns, store)
    assert restarted.job(cid, done["id"]).status == "done"
    assert (restarted.job(cid, "job-stuck").status, restarted.job(cid, "job-stuck").error) == (
        "failed",
        "interrupted",
    )


@pytest.mark.feature("FP-130")
async def test_place_pictures_follow_the_season_outside_and_inside(make_app: MakeApp) -> None:
    """B8-07 (legacy season `vegetationDescription` / `interiorDescription`): an exposed place
    gets the season's vegetation, a place without weather its interior text."""
    painted = base64.b64encode(png()).decode()
    app, http, cid, fake = await started(
        make_app, {"image_prompt": ["Outside.", "Inside."], "image": [painted, painted]}
    )

    def seasons(s: GameState) -> None:
        for season in s.calendar.seasons:
            season.vegetation, season.interior = f"{season.name} leaves", f"{season.name} lamps"
        s.locations["old-mill"].generation_hints.weather = WeatherExposure.NONE

    edit(app, cid, seasons)
    s = state(app, cid)
    season = s.calendar.seasons[clock(s.calendar, s.time).date.season].name
    for place in ("village-green", "old-mill"):
        job = await http.post(
            f"{API}/campaigns/{cid}/images/requests", json={"kind": "location", "id": place}
        )
        assert (await _finished(http, cid, job.json()["id"]))["status"] == "done"
    outside, inside = [r.messages[0].content for r in fake.requests if r.purpose == "image_prompt"]
    assert f"{season} leaves" in outside and "lamps" not in outside
    assert f"{season} lamps" in inside and "leaves" not in inside


# --- item to currency (FP-086) -----------------------------------------------------------------


@pytest.mark.feature("FP-086")
async def test_an_item_stack_becomes_currency_exactly_once(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)

    def loot(s: GameState) -> None:
        s.things["gem"] = Thing(id="gem", name="Gem", value=12)
        s.things["rock"] = Thing(id="rock", name="Rock")
        s.things["well"] = Thing(id="well", name="Well", kind=ThingKind.SCENERY, value=5)
        s.actors["player"].inventory |= {"gem": 3, "rock": 1}
        s.locations["village-green"].things["well"] = 1

    edit(app, cid, loot)
    url = f"{API}/campaigns/{cid}/things"
    preview = (await http.get(f"{url}/gem/currency-conversion")).json()
    assert preview == {
        "thing_id": "gem",
        "name": "Gem",
        "count": 3,
        "unit_value": 12,
        "total_value": 36,
    }
    coins = state(app, cid).actors["player"].currency
    stale = await http.post(f"{url}/gem/convert-to-currency", json=preview | {"count": 2})
    assert stale.status_code == 409
    done = await http.post(f"{url}/gem/convert-to-currency", json=preview)
    assert done.status_code == 200
    after = state(app, cid)
    assert after.actors["player"].currency == coins + 36 and "gem" not in after.things
    assert (await http.post(f"{url}/gem/convert-to-currency", json=preview)).status_code == 422
    for thing_id in ("rock", "well"):  # no value; scenery the player does not carry
        assert (await http.get(f"{url}/{thing_id}/currency-conversion")).status_code == 422


# --- NPC editing (FP-050) ----------------------------------------------------------------------


@pytest.mark.feature("FP-050")
async def test_npcs_are_edited_only_by_the_game_master_and_validated(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    url = f"{API}/campaigns/{cid}/npcs/hedda-brook"
    before = state(app, cid)
    assert (await http.put(url, json={"description": "A spy."})).status_code == 403
    assert state(app, cid) == before
    await gm(http, cid)
    bars = list(state(app, cid).actors["hedda-brook"].need_bars)
    edited = await http.put(
        url,
        json={
            "description": "A spy.",
            "is_hostile": True,
            "important_memories": ["Saw Ash steal bread."],
            "need_bars": {bars[0]: 10**6},
        },
    )
    assert edited.status_code == 200, edited.text
    hedda = state(app, cid).actors["hedda-brook"]
    assert hedda.description == "A spy." and hedda.is_hostile
    assert hedda.need_bars[bars[0]] <= 100_000  # clamped to the bar
    for wrong in ({"faction_id": "ghost"}, {"inventory": {}}, {"need_bars": {"ghost": 1}}):
        assert (await http.put(url, json=wrong)).status_code == 422, wrong
    assert (await http.put(f"{API}/campaigns/{cid}/npcs/player", json={})).status_code == 404


@pytest.mark.feature("FP-130")
async def test_an_exit_picture_shows_in_the_scene(make_app: MakeApp) -> None:
    """F7: the scene's exits carry their picture, so the UI can show it next to the way."""
    _, http, cid, _ = await started(make_app)
    exit_id = (await http.get(f"{API}/campaigns/{cid}/scene")).json()["exits"][0]["id"]
    uploaded = await _upload(http, cid, png(), kind="exit", target=exit_id)
    assert uploaded.status_code == 201, uploaded.text
    exits = (await http.get(f"{API}/campaigns/{cid}/scene")).json()["exits"]
    assert exits[0]["image_id"] == uploaded.json()["image_id"]
