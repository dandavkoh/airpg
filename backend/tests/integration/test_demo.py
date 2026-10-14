from pathlib import Path

import pytest

from app.persistence.repository import JsonCampaignRepository
from tests import demo

pytestmark = pytest.mark.anyio


@pytest.mark.feature("NF-13")
async def test_the_demo_campaign_is_generated_deterministically(tmp_path: Path) -> None:
    states = []
    for name in ("a", "b"):
        cid = await demo.build(tmp_path / name)
        _, state = JsonCampaignRepository(tmp_path / name).load(cid)
        # real timestamps are the only difference
        state.history = [e.model_copy(update={"created_at": None}) for e in state.history]
        states.append(state)
    assert states[0] == states[1]
    assert states[0].actors["player"].location_id == "old-mill"
    assert len(states[0].history) == 4  # intro, input, narration, move
