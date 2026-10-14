"""Performance budget of B8 (roadmap B8, step 3): a turn with the fake AI under 200 ms
without AI time, writing a 4 MB save under 100 ms. Medians of several runs; the realistic
state carries a long history so the measured costs (validation, deep copies, atomic write)
grow as they would in a long campaign."""

import statistics
import time
from pathlib import Path

import pytest

from app.application.campaign_service import CampaignService
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Role
from app.persistence.repository import JsonCampaignRepository
from tests import scripts
from tests.api.test_turns import API, MakeApp, merge, play, started
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RUNS = 5
PROSE = "The river runs slow past the mill, and the miller counts sacks of grain. " * 6


def _grown(state: GameState, entries: int) -> GameState:
    state.history += [
        HistoryEntry(id=f"filler-{i}", role=Role.ASSISTANT, kind="player-action", content=PROSE)
        for i in range(entries)
    ]
    return state


async def test_a_turn_without_ai_time_stays_under_200_ms(make_app: MakeApp) -> None:
    turns = [scripts.turn(f"You wait {i}.", scripts.intent(minutes=1)) for i in range(RUNS + 1)]
    app, http, cid, _ = await started(make_app, merge(*turns))
    rules = (await http.get(f"{API}/campaigns/{cid}/rules")).json()
    await http.put(f"{API}/campaigns/{cid}/rules", json=rules | {"housekeeping_interval": 99})
    service: CampaignService = app.state.campaigns
    campaign, state = service.repo.load(cid)
    service.repo.save(cid, _grown(state, 2000), campaign.version)  # ~1 MB of story
    await play(http, cid, "I wait.", "warm-up")
    times = []
    for i in range(RUNS):
        start = time.perf_counter()
        turn, _ = await play(http, cid, "I wait.", f"t{i}")
        times.append(time.perf_counter() - start)
        assert turn["status"] == "completed"
    median = statistics.median(times)
    print(f"turn median {median * 1000:.1f} ms over {RUNS} runs")
    assert median < 0.200


def test_writing_a_4_mb_save_stays_under_100_ms(tmp_path: Path) -> None:
    repo = JsonCampaignRepository(tmp_path)
    state = _grown(small_state(), 8000)
    campaign = repo.create("c", "Big", state)
    size = (tmp_path / "campaigns" / "c" / "state.json").stat().st_size
    assert size > 4_000_000, size
    times = []
    for _ in range(RUNS):
        start = time.perf_counter()
        campaign = repo.save("c", state, campaign.version)
        times.append(time.perf_counter() - start)
    median = statistics.median(times)
    print(f"4 MB save ({size / 1e6:.1f} MB) median {median * 1000:.1f} ms over {RUNS} runs")
    assert median < 0.100
