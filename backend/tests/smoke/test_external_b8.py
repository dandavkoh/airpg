"""B6–B8 prompt smoke (B8, with approval): the prompts new since the B5 smoke against the
first provider of AI_PROVIDERS. The campaign is the deterministic demo (fake AI), so only the
calls under test go to the provider. Run only with approval (AGENTS.md §2):

    RUN_EXTERNAL_AI_TESTS=1 uv run pytest tests/smoke/test_external_b8.py -m external_ai -s

About 7 calls (calendar 1, NPC level-up 1, NPC details 1, region 2, stream 1, plus repairs);
with a slow model several minutes each.
"""

import dataclasses
import json
import os
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.ai.gateway import Message, TextDelta, TextRequest, TextResult
from app.application.background_jobs import BackgroundJobs
from app.application.campaign_service import CampaignService
from app.core.settings import Settings
from app.domain.state import invariant_violations
from app.main import create_app
from tests import demo

pytestmark = [
    pytest.mark.external_ai,
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.environ.get("RUN_EXTERNAL_AI_TESTS") != "1",
        reason="external AI calls need RUN_EXTERNAL_AI_TESTS=1 and approval (AGENTS.md §2)",
    ),
]
API = "/api/v1"


def show(name: str, started: float, **fields: object) -> None:
    extra = " ".join(f"{k}={json.dumps(v, ensure_ascii=False)[:400]}" for k, v in fields.items())
    print(f"SMOKE {name} seconds={time.perf_counter() - started:.0f} {extra}")


async def _app(tmp_path: Path) -> tuple[FastAPI, str]:
    cid = await demo.build(tmp_path)  # fake AI, deterministic
    settings = Settings(data_dir=tmp_path, ai_background_enabled=True)  # providers from .env
    if not settings.ai_providers.strip():
        pytest.skip("no provider configured in AI_PROVIDERS")
    first = json.loads(settings.ai_providers)[:1]
    return create_app(settings.model_copy(update={"ai_providers": json.dumps(first)})), cid


async def test_streamed_tokens_are_counted(tmp_path: Path) -> None:
    """B8-11: the usage chunk of a stream (`stream_options.include_usage`)."""
    app, _ = await _app(tmp_path)
    service: CampaignService = app.state.campaigns
    t, final = time.perf_counter(), None
    req = TextRequest(purpose="narration", messages=(Message("user", "Count from 1 to 30."),))
    async for item in service.gateway().stream_text(req):
        if not isinstance(item, TextDelta):
            final = item
    assert isinstance(final, TextResult)
    show("stream_usage", t, usage=dataclasses.asdict(final.usage) if final.usage else None)
    assert final.usage is not None and final.usage.completion_tokens


async def test_calendar_with_season_texts_and_progress(tmp_path: Path) -> None:
    """B8-07, B8-10: the calendar generator writes vegetation and interior texts; the stream
    reports `receiving` progress."""
    app, cid = await _app(tmp_path)
    service: CampaignService = app.state.campaigns
    t = time.perf_counter()
    with app.state.progress.track("smoke-calendar"):
        calendar = await service.generate_calendar(service.state(cid).world)
    steps = [e.step for e in app.state.progress.channels["smoke-calendar"].events]
    show(
        "calendar",
        t,
        seasons=[(s.name, s.vegetation, s.interior) for s in calendar.seasons],
        receiving=steps.count("receiving"),
    )
    assert all(s.vegetation and s.interior for s in calendar.seasons)
    assert steps[-1] == "done" and "receiving" in steps


async def test_npc_level_up_brings_abilities_and_points(tmp_path: Path) -> None:
    """B8-03 (PROG-9): `npc_progression` through the game master tool."""
    app, cid = await _app(tmp_path)
    service: CampaignService = app.state.campaigns
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://smoke", timeout=None
    ) as http:
        rules = (await http.get(f"{API}/campaigns/{cid}/rules")).json()
        await http.put(f"{API}/campaigns/{cid}/rules", json=rules | {"game_master_mode": True})
        npc = next(a for a in service.state(cid).actors.values() if a.is_npc and not a.is_dead)
        t = time.perf_counter()
        body = {"type": "set_level", "actor_id": npc.id, "level": npc.level + 1}
        response = await http.post(f"{API}/campaigns/{cid}/admin/commands", json=body)
        assert response.status_code == 200, response.text
    after = service.state(cid).actors[npc.id]
    new = [a for a in after.abilities if a.level == npc.level + 1]
    show(
        "npc_level_up",
        t,
        npc=npc.name,
        abilities=[a.name for a in new],
        attributes={k: after.attributes[k] - npc.attributes[k] for k in npc.attributes},
        skills={k: v for k, v in after.skills.items() if v != npc.skills.get(k)},
    )
    assert len(new) == service.rules_of(service.state(cid)).abilities_per_level


async def test_a_sketched_npc_gets_its_details(tmp_path: Path) -> None:
    """B8-09: the background job `flesh_out` (`npc_details`)."""
    app, cid = await _app(tmp_path)
    service: CampaignService = app.state.campaigns
    campaign, state = service.repo.load(cid)
    npc = next(a for a in state.actors.values() if a.is_npc and not a.is_dead)
    npc.sketch, npc.class_name, npc.race = True, "", ""
    service.repo.save(cid, state, campaign.version)
    t = time.perf_counter()
    calls = await BackgroundJobs(service).run(cid)
    after = service.state(cid).actors[npc.id]
    show(
        "npc_details",
        t,
        calls=calls,
        npc=after.name,
        class_name=after.class_name,
        race=after.race,
        goals=after.personality.goals,
        inventory=[service.state(cid).things[i].name for i in after.inventory],
    )
    assert not after.sketch and after.class_name


async def test_a_neighbouring_region_is_generated_with_the_vehicle_schema(tmp_path: Path) -> None:
    """B8-08: `generate_region` with `vehicles`; vehicles are the model's choice, the plan
    must pass the schema and the checks either way."""
    app, cid = await _app(tmp_path)
    service: CampaignService = app.state.campaigns
    state = service.state(cid)
    stub = next(iter(state.region_stubs.values()))
    t = time.perf_counter()
    grown = await service.generation(state).expand(state, stub.entrance_stub_id)
    assert invariant_violations(grown) == []
    region = [loc for loc in grown.locations.values() if loc.region_id == stub.id]
    vehicles = [
        (loc.name, loc.vehicle.whole_region, loc.vehicle.destination_ids)
        for loc in grown.locations.values()
        if loc.vehicle
    ]
    show("region", t, region=stub.name, locations=[loc.name for loc in region], vehicles=vehicles)
    assert stub.id in grown.regions and region
