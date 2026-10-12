"""TI-12: the new data model represents all 28 legacy saves (read-only test corpus)."""

import hashlib
import json
from functools import cache
from pathlib import Path

import pytest

from app.persistence.repository import JsonCampaignRepository
from tests.legacy_fixtures.loader import FIXTURE_DIRS, LegacySave, load_legacy_save

pytestmark = pytest.mark.feature("TI-12")

# Every repair the loader may make; each is described in docs/data-model.md §6.
DOCUMENTED_REPAIRS = {
    "placeholder status effect dropped",
    "non-numeric item value/weight ignored",
    "invalid module slots dropped",
    "dangling stub origin dropped",
    "actor skill missing from skills.json registered",
}


@cache
def _load(path: Path) -> LegacySave:
    return load_legacy_save(path)


def _ids(path: Path) -> str:
    return path.parent.name if path.name == "save" else path.name


def _hashes() -> dict[Path, str]:
    return {
        file: hashlib.sha256(file.read_bytes()).hexdigest()
        for directory in FIXTURE_DIRS
        for file in sorted(directory.iterdir())
    }


def test_the_corpus_has_28_saves() -> None:
    assert len(FIXTURE_DIRS) == 28
    assert all((d / "metadata.json").is_file() for d in FIXTURE_DIRS)


def test_loading_leaves_the_legacy_files_unchanged() -> None:
    before = _hashes()
    for directory in FIXTURE_DIRS:
        load_legacy_save(directory)
    assert _hashes() == before


@pytest.mark.feature("FP-102")
def test_format_1_0_need_bars_are_scaled_like_legacy_did() -> None:
    old = _load(FIXTURE_DIRS[-1])
    assert old.metadata["saveFileSaveVersion"] == 1
    assert old.state.actors[old.state.player_id].need_bars["stamina"] == 1000  # stored: 100
    current = _load(FIXTURE_DIRS[0])
    assert current.metadata["saveFileSaveVersion"] == 1.2
    assert max(v for a in current.state.actors.values() for v in a.need_bars.values()) <= 1000


@pytest.mark.parametrize("path", FIXTURE_DIRS, ids=_ids)
def test_save_loads_and_entity_counts_match_its_metadata(path: Path) -> None:
    save = _load(path)
    meta, state = save.metadata, save.state
    assert len(state.actors) == meta["totalPlayers"]
    assert len(state.things) == meta["totalThings"]
    assert len(state.locations) == meta["totalLocations"]
    assert len(state.regions) == meta["totalRegions"]
    assert len(state.factions) == meta["totalFactions"]
    assert len(state.exits) == save.exits_embedded  # D-02: metadata counted the global map
    for key, collection in [
        ("totalTrackers", state.trackers),
        ("totalScheduledEvents", state.scheduled_events),
        ("totalMysteryBoxes", state.mystery_boxes),
        ("totalMysteryThreads", state.mystery_threads),
    ]:
        assert len(collection) == meta.get(key, 0)
    assert len(state.history) == meta["chatHistoryLength"]
    skills_json = json.loads((path / "skills.json").read_bytes())
    assert len(skills_json) == meta["totalSkills"]
    assert {s["name"] for s in skills_json} <= {s.label for s in state.skills.values()}
    assert state.player_id == meta["playerId"].replace("_", "-").lower()
    assert set(save.repairs) <= DOCUMENTED_REPAIRS


@pytest.mark.parametrize("path", FIXTURE_DIRS, ids=_ids)
def test_save_roundtrips_through_the_campaign_store(path: Path, tmp_path: Path) -> None:
    state = _load(path).state
    repo = JsonCampaignRepository(tmp_path / "data")
    repo.create("legacy", "Legacy", state)
    assert repo.load("legacy")[1] == state
