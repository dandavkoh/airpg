import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import AppError
from app.domain.state import SCHEMA_VERSION, GameState
from app.persistence import repository as repository_module
from app.persistence.migrations import MigrationError, migrate
from app.persistence.repository import JsonCampaignRepository
from tests.factories import small_state


def _clock() -> Iterator[datetime]:
    t = datetime(2026, 10, 12, tzinfo=UTC)
    while True:
        t += timedelta(seconds=1)
        yield t


@pytest.fixture
def repo(tmp_path: Path) -> JsonCampaignRepository:
    ticks = _clock()
    return JsonCampaignRepository(tmp_path / "data", keep_snapshots=3, now=lambda: next(ticks))


def _code(error: pytest.ExceptionInfo[AppError]) -> str:
    return str(error.value.code)


@pytest.mark.feature("FP-100")
def test_state_roundtrips_through_the_store_unchanged(repo: JsonCampaignRepository) -> None:
    state = small_state()
    created = repo.create("ember", "Ember Hollow", state)
    campaign, loaded = repo.load("ember")
    assert loaded == state
    assert campaign == created and campaign.version == 1
    assert campaign.schema_version == SCHEMA_VERSION


@pytest.mark.feature("NF-06")
def test_campaign_list_is_sorted_by_last_played_and_filtered_by_owner(
    repo: JsonCampaignRepository, tmp_path: Path
) -> None:
    repo.create("first", "First", small_state(), owner_id="ann")
    repo.create("second", "Second", small_state(), owner_id="bob")
    campaign, state = repo.load("first")
    repo.save("first", state, campaign.version)
    broken = tmp_path / "data" / "campaigns" / "broken"
    broken.mkdir()
    (broken / "campaign.json").write_text("{not json")
    assert [c.id for c in repo.list_campaigns()] == ["first", "second"]
    assert [c.id for c in repo.list_campaigns(owner_id="bob")] == ["second"]


@pytest.mark.feature("TI-11")
def test_save_rejects_a_stale_version(repo: JsonCampaignRepository) -> None:
    repo.create("ember", "Ember", small_state())
    campaign, state = repo.load("ember")
    state.time = state.time.plus(5)
    saved = repo.save("ember", state, expected_version=campaign.version)
    assert saved.version == 2 and saved.updated_at > campaign.updated_at
    with pytest.raises(AppError) as error:
        repo.save("ember", state, expected_version=1)
    assert _code(error) == "conflict"
    assert repo.load("ember")[1].time == state.time


def test_an_inconsistent_state_is_never_written(repo: JsonCampaignRepository) -> None:
    repo.create("ember", "Ember", small_state())
    campaign, state = repo.load("ember")
    state.actors["hero"].location_id = "nowhere"  # in-place change bypasses validation
    with pytest.raises(ValueError, match="unknown location"):
        repo.save("ember", state, campaign.version)
    assert repo.load("ember")[1] == small_state()


def test_creating_an_existing_campaign_is_a_conflict(repo: JsonCampaignRepository) -> None:
    repo.create("ember", "Ember", small_state())
    with pytest.raises(AppError) as error:
        repo.create("ember", "Again", small_state())
    assert _code(error) == "conflict"


@pytest.mark.parametrize(
    "content",
    [
        b"{truncated",
        b"[]",
        b'{"schema_version": 1}',
        b'{"schema_version": 99}',
        "localized",
    ],
)
def test_a_corrupt_state_is_reported_and_left_untouched(
    repo: JsonCampaignRepository, tmp_path: Path, content: bytes | str
) -> None:
    repo.create("ember", "Ember", small_state())
    path = tmp_path / "data" / "campaigns" / "ember" / "state.json"
    if content == "localized":
        content = path.read_bytes().replace(b'"minute":600', b'"minute":"1.000"', 1)
    assert isinstance(content, bytes)
    path.write_bytes(content)
    with pytest.raises(AppError) as error:
        repo.load("ember")
    assert _code(error) == "campaign_corrupt" and error.value.status == 500
    assert path.read_bytes() == content  # no automatic repair, no deletion


def test_unknown_campaigns_and_snapshots_are_not_found(repo: JsonCampaignRepository) -> None:
    with pytest.raises(AppError) as error:
        repo.load("missing")
    assert _code(error) == "not_found"
    repo.create("ember", "Ember", small_state())
    with pytest.raises(AppError) as error:
        repo.restore("ember", "000009-t0-manual")
    assert _code(error) == "not_found"
    with pytest.raises(AppError) as error:
        repo.load("../ember")
    assert _code(error) == "validation_error"


@pytest.mark.feature("FP-101")
def test_snapshots_rotate_into_the_trash(repo: JsonCampaignRepository, tmp_path: Path) -> None:
    repo.create("ember", "Ember", small_state())
    for _ in range(5):
        repo.snapshot("ember", "autosave")
    assert [s.id for s in repo.list_snapshots("ember")] == [
        "000003-t0-autosave",
        "000004-t0-autosave",
        "000005-t0-autosave",
    ]
    trashed = sorted(
        p.name for p in (tmp_path / "data" / "trash" / "snapshots" / "ember").iterdir()
    )
    assert trashed == ["000001-t0-autosave.json", "000002-t0-autosave.json"]


@pytest.mark.feature("NF-02")
def test_restore_replaces_the_state_after_snapshotting_the_current_one(
    repo: JsonCampaignRepository,
) -> None:
    repo.create("ember", "Ember", small_state())
    before = repo.snapshot("ember", "manual")
    campaign, state = repo.load("ember")
    state.actors["hero"].currency = 99
    repo.save("ember", state, campaign.version)

    restored = repo.restore("ember", before.id)
    assert restored.version == 3
    assert repo.load("ember")[1].actors["hero"].currency == 0
    assert [s.reason for s in repo.list_snapshots("ember")] == ["manual", "pre-restore"]
    repo.restore("ember", repo.list_snapshots("ember")[-1].id)  # undo the restore
    assert repo.load("ember")[1].actors["hero"].currency == 99


def test_delete_moves_the_campaign_to_the_trash(
    repo: JsonCampaignRepository, tmp_path: Path
) -> None:
    repo.create("ember", "Ember", small_state())
    repo.delete("ember")
    with pytest.raises(AppError):
        repo.load("ember")
    [trashed] = (tmp_path / "data" / "trash" / "campaigns").iterdir()
    assert trashed.name.startswith("ember-")
    assert GameState.model_validate_json((trashed / "state.json").read_bytes(), strict=True)


@pytest.mark.feature("FP-102")
def test_migrations_run_in_order_on_a_copy() -> None:
    steps = {
        1: lambda d: d | {"steps": [*d.get("steps", []), "1->2"]},
        2: lambda d: d | {"steps": [*d["steps"], "2->3"]},
    }
    raw: dict[str, Any] = {"schema_version": 1}
    assert migrate(raw, steps, target=3) == {"schema_version": 3, "steps": ["1->2", "2->3"]}
    assert raw == {"schema_version": 1}
    assert migrate({"schema_version": 3}, steps, target=3) == {"schema_version": 3}
    for bad, message in [
        ({"schema_version": 4}, "newer"),
        ({"schema_version": 0}, "invalid"),
        ({"schema_version": True}, "invalid"),
        ({}, "invalid"),
    ]:
        with pytest.raises(MigrationError, match=message):
            migrate(bad, steps, target=3)
    with pytest.raises(MigrationError, match="no migration from schema_version 1"):
        migrate({"schema_version": 1}, {}, target=2)


@pytest.mark.feature("FP-102")
def test_loading_an_old_format_snapshots_first_and_writes_the_new_format(
    repo: JsonCampaignRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.create("ember", "Ember", small_state())
    path = tmp_path / "data" / "campaigns" / "ember" / "state.json"
    old = json.loads(path.read_bytes())
    old["schema_version"] = 0
    old["player"] = old.pop("player_id")  # pretend version 0 named it differently
    path.write_text(json.dumps(old))

    def step(raw: dict[str, Any]) -> dict[str, Any]:
        raw = dict(raw)
        raw["player_id"] = raw.pop("player")
        raw["schema_version"] = SCHEMA_VERSION
        return raw

    monkeypatch.setattr(repository_module, "migrate", step)
    campaign, state = repo.load("ember")
    assert state == small_state()
    [snapshot] = repo.list_snapshots("ember")
    assert snapshot.reason == "pre-migration"
    snapshot_file = path.parent / "snapshots" / f"{snapshot.id}.json"
    assert json.loads(snapshot_file.read_bytes())["schema_version"] == 0
    assert json.loads(path.read_bytes())["schema_version"] == SCHEMA_VERSION


@pytest.mark.feature("FP-034")
def test_version_1_abilities_lose_their_level() -> None:
    """Version 2: abilities have no level of their own (they grow with their owner)."""
    ability = {"name": "Night Eyes", "description": "", "short_description": "", "type": "Passive"}
    old: dict[str, Any] = {
        "schema_version": 1,
        "actors": {
            "player": {
                "abilities": [ability | {"level": 2}],
                "pending_abilities": {"3": [ability | {"name": "Calm Mind", "level": 3}]},
            },
            "hedda": {"name": "Hedda"},
        },
    }
    new = migrate(old, target=2)
    player = new["actors"]["player"]
    assert player["abilities"] == [ability]
    assert player["pending_abilities"] == {"3": [ability | {"name": "Calm Mind"}]}
    assert new["actors"]["hedda"] == {"name": "Hedda"}
    assert old["actors"]["player"]["abilities"][0]["level"] == 2  # the input stays as it was
