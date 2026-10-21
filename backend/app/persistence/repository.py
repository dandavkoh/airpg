"""Campaign storage (FP-100, FP-101, FP-102, NF-06, ADR-06, ADR-07, architecture §8).

`CampaignRepository` is the seam for a later SQL implementation; `JsonCampaignRepository`
is the only implementation. Layout below `DATA_DIR`:

    campaigns/<id>/campaign.json            metadata (name, owner, version, timestamps)
    campaigns/<id>/state.json               GameState, written atomically
    campaigns/<id>/snapshots/<seq>-t<turn>-<reason>.json
    campaigns/<id>/turns/<turn_id>.json     turn log (written by the turn service)
    trash/campaigns/<id>-<utc timestamp>/   deleted campaigns (nothing is hard-deleted)
    trash/snapshots/<id>/<snapshot>.json    snapshots rotated out
"""

import json
import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from app.core.errors import AppError, ErrorCode
from app.domain.fields import Name
from app.domain.ids import Id
from app.domain.state import SCHEMA_VERSION, GameState
from app.domain.world.profile import StartProfile
from app.persistence.json_store import atomic_write, check_id, move, safe_path
from app.persistence.migrations import MigrationError, migrate

log = logging.getLogger(__name__)

DEFAULT_KEEP_SNAPSHOTS = 20
_SNAPSHOT = re.compile(r"^(\d{6})-t(\d+)-([a-z0-9-]+)$")


class Campaign(BaseModel):
    id: Id
    name: Name
    owner_id: Id | None = None
    created_at: datetime
    updated_at: datetime  # "last played" for the campaign overview (NF-06)
    schema_version: int
    version: int = Field(1, ge=1)  # optimistic lock, +1 per save
    last_turn: int = Field(0, ge=0)


class SnapshotInfo(BaseModel):
    id: Id
    seq: int
    turn: int
    reason: Id
    created_at: datetime


class CampaignRepository(Protocol):
    def list_campaigns(self, owner_id: str | None = None) -> list[Campaign]: ...
    def create(
        self, campaign_id: str, name: str, state: GameState, owner_id: str | None = None
    ) -> Campaign: ...
    def load(self, campaign_id: str) -> tuple[Campaign, GameState]: ...
    def save(
        self,
        campaign_id: str,
        state: GameState,
        expected_version: int,
        last_turn: int | None = None,
    ) -> Campaign: ...
    def rename(self, campaign_id: str, name: str) -> Campaign: ...
    def write_turn(self, campaign_id: str, turn_id: str, data: bytes) -> None: ...
    def read_turn(self, campaign_id: str, turn_id: str) -> bytes | None: ...
    def list_turns(self, campaign_id: str) -> list[bytes]: ...
    def snapshot(self, campaign_id: str, reason: str) -> SnapshotInfo: ...
    def list_snapshots(self, campaign_id: str) -> list[SnapshotInfo]: ...
    def restore(self, campaign_id: str, snapshot_id: str) -> Campaign: ...
    def delete_snapshot(self, campaign_id: str, snapshot_id: str) -> None: ...
    def delete(self, campaign_id: str) -> None: ...


def _not_found(what: str) -> AppError:
    return AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"{what} does not exist")


def _corrupt(campaign_id: str, error: Exception) -> AppError:
    log.error("campaign_corrupt", extra={"campaign_id": campaign_id, "error": str(error)[:2000]})
    return AppError(
        ErrorCode.CAMPAIGN_CORRUPT,
        500,
        "Campaign data is corrupt",
        "The saved state cannot be read; restore a snapshot.",
    )


# ponytail: one backend process is assumed (architecture §8.2); the per-campaign asyncio
# lock lives in the turn service (B5). `expected_version` catches writers that overlap anyway.
class JsonCampaignRepository:
    def __init__(
        self,
        data_dir: Path,
        keep_snapshots: int = DEFAULT_KEEP_SNAPSHOTS,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if keep_snapshots < 1:
            raise ValueError("keep_snapshots must be at least 1")
        self.campaigns = data_dir / "campaigns"
        self.trash = data_dir / "trash"
        self.keep_snapshots = keep_snapshots
        self.now = now

    # --- paths and raw io ------------------------------------------------------------

    def _dir(self, campaign_id: str) -> Path:
        return safe_path(self.campaigns, campaign_id)

    def _existing_dir(self, campaign_id: str) -> Path:
        directory = self._dir(campaign_id)
        if not (directory / "campaign.json").is_file():
            raise _not_found(f"campaign {campaign_id!r}")
        return directory

    def _read_campaign(self, campaign_id: str) -> Campaign:
        path = self._existing_dir(campaign_id) / "campaign.json"
        try:
            return Campaign.model_validate_json(path.read_bytes(), strict=True)
        except ValidationError as e:
            raise _corrupt(campaign_id, e) from e

    def _write_campaign(self, campaign: Campaign) -> None:
        atomic_write(self._dir(campaign.id) / "campaign.json", _dump(campaign))

    def _parse_state(self, campaign_id: str, data: bytes) -> tuple[GameState, bool]:
        """Strict parse (TI-15); older schema versions are migrated. Returns (state, migrated)."""
        try:
            raw = json.loads(data)
            if not isinstance(raw, dict):
                raise MigrationError("state.json is not an object")
            if raw.get("schema_version") == SCHEMA_VERSION:
                return GameState.model_validate_json(data, strict=True), False
            migrated = json.dumps(migrate(raw))
            return GameState.model_validate_json(migrated, strict=True), True
        except ValueError as e:  # also JSONDecodeError, ValidationError, MigrationError
            raise _corrupt(campaign_id, e) from e

    # --- campaigns -------------------------------------------------------------------

    def list_campaigns(self, owner_id: str | None = None) -> list[Campaign]:
        """All readable campaigns, most recently played first."""
        found = []
        for meta in sorted(self.campaigns.glob("*/campaign.json")):
            try:
                campaign = Campaign.model_validate_json(meta.read_bytes(), strict=True)
            except ValidationError as e:
                log.warning("campaign_unreadable", extra={"path": str(meta), "error": str(e)})
                continue
            if owner_id is None or campaign.owner_id == owner_id:
                found.append(campaign)
        return sorted(found, key=lambda c: c.updated_at, reverse=True)

    def create(
        self, campaign_id: str, name: str, state: GameState, owner_id: str | None = None
    ) -> Campaign:
        directory = self._dir(campaign_id)
        if directory.exists():
            raise AppError(ErrorCode.CONFLICT, 409, "Conflict", f"{campaign_id!r} exists")
        now = self.now()
        campaign = Campaign(
            id=campaign_id,
            name=name,
            owner_id=owner_id,
            created_at=now,
            updated_at=now,
            schema_version=SCHEMA_VERSION,
        )
        atomic_write(directory / "state.json", _checked_dump(state))
        self._write_campaign(campaign)  # last: a campaign without state.json never exists
        return campaign

    def load(self, campaign_id: str) -> tuple[Campaign, GameState]:
        campaign = self._read_campaign(campaign_id)
        path = self._dir(campaign_id) / "state.json"
        try:
            data = path.read_bytes()
        except FileNotFoundError as e:
            raise _corrupt(campaign_id, e) from e
        state, migrated = self._parse_state(campaign_id, data)
        if migrated:  # a snapshot before every migration, then persist the new format
            self.snapshot(campaign_id, "pre-migration")
            atomic_write(path, _checked_dump(state))
            campaign = campaign.model_copy(update={"schema_version": SCHEMA_VERSION})
            self._write_campaign(campaign)
        return campaign, state

    def save(
        self,
        campaign_id: str,
        state: GameState,
        expected_version: int,
        last_turn: int | None = None,
    ) -> Campaign:
        campaign = self._read_campaign(campaign_id)
        if campaign.version != expected_version:
            raise AppError(
                ErrorCode.CONFLICT,
                409,
                "Conflict",
                f"campaign is at version {campaign.version}, not {expected_version}",
            )
        atomic_write(self._dir(campaign_id) / "state.json", _checked_dump(state))
        # ponytail: state.json and campaign.json are two atomic writes; a crash between them
        # leaves the new state with the old version number (no data loss). One file if it bites.
        update: dict[str, object] = {"version": campaign.version + 1, "updated_at": self.now()}
        if last_turn is not None:
            update["last_turn"] = last_turn
        campaign = campaign.model_copy(update=update)
        self._write_campaign(campaign)
        return campaign

    def rename(self, campaign_id: str, name: str) -> Campaign:
        campaign = self._read_campaign(campaign_id).model_copy(update={"name": name})
        self._write_campaign(campaign)
        return campaign

    # --- turn log --------------------------------------------------------------------

    def write_turn(self, campaign_id: str, turn_id: str, data: bytes) -> None:
        directory = self._existing_dir(campaign_id) / "turns"
        atomic_write(safe_path(directory, turn_id, suffix=".json"), data)

    def read_turn(self, campaign_id: str, turn_id: str) -> bytes | None:
        path = safe_path(self._existing_dir(campaign_id) / "turns", turn_id, suffix=".json")
        return path.read_bytes() if path.is_file() else None

    def list_turns(self, campaign_id: str) -> list[bytes]:
        directory = self._existing_dir(campaign_id) / "turns"
        return [path.read_bytes() for path in directory.glob("*.json")]

    def delete(self, campaign_id: str) -> None:
        """Moves the whole campaign to the trash."""
        directory = self._existing_dir(campaign_id)
        stamp = self.now().strftime("%Y%m%dt%H%M%S%fz")
        move(directory, safe_path(self.trash / "campaigns", f"{campaign_id}-{stamp}"[:64]))

    # --- snapshots (FP-101, NF-02) ---------------------------------------------------

    def _snapshot_dir(self, campaign_id: str) -> Path:
        return self._existing_dir(campaign_id) / "snapshots"

    def list_snapshots(self, campaign_id: str) -> list[SnapshotInfo]:
        """Oldest first."""
        infos = []
        for path in self._snapshot_dir(campaign_id).glob("*.json"):
            match = _SNAPSHOT.match(path.stem)
            if match:
                seq, turn, reason = match.groups()
                created = datetime.fromtimestamp(path.stat().st_mtime, UTC)
                infos.append(
                    SnapshotInfo(
                        id=path.stem,
                        seq=int(seq),
                        turn=int(turn),
                        reason=reason,
                        created_at=created,
                    )
                )
        return sorted(infos, key=lambda s: s.seq)

    def snapshot(self, campaign_id: str, reason: str) -> SnapshotInfo:
        """Copies the current state.json; the oldest snapshots beyond `keep_snapshots` move
        to the trash."""
        check_id(reason)
        campaign = self._read_campaign(campaign_id)
        existing = self.list_snapshots(campaign_id)
        seq = existing[-1].seq + 1 if existing else 1
        snapshot_id = f"{seq:06d}-t{campaign.last_turn}-{reason}"[:64].rstrip("-")
        data = (self._dir(campaign_id) / "state.json").read_bytes()
        atomic_write(safe_path(self._snapshot_dir(campaign_id), snapshot_id, suffix=".json"), data)
        everything = self.list_snapshots(campaign_id)
        for old in everything[: max(0, len(everything) - self.keep_snapshots)]:
            source = safe_path(self._snapshot_dir(campaign_id), old.id, suffix=".json")
            move(source, safe_path(self.trash / "snapshots", campaign_id, old.id, suffix=".json"))
        return next(s for s in everything if s.id == snapshot_id)

    def delete_snapshot(self, campaign_id: str, snapshot_id: str) -> None:
        """Moves one snapshot to the trash, like the rotation does with old ones."""
        source = safe_path(self._snapshot_dir(campaign_id), snapshot_id, suffix=".json")
        if not source.is_file():
            raise _not_found(f"snapshot {snapshot_id!r}")
        move(source, safe_path(self.trash / "snapshots", campaign_id, snapshot_id, suffix=".json"))

    def restore(self, campaign_id: str, snapshot_id: str) -> Campaign:
        """Replaces the state with a snapshot; the current state is snapshotted first."""
        campaign = self._read_campaign(campaign_id)
        source = safe_path(self._snapshot_dir(campaign_id), snapshot_id, suffix=".json")
        if not source.is_file():
            raise _not_found(f"snapshot {snapshot_id!r}")
        state, _ = self._parse_state(campaign_id, source.read_bytes())
        self.snapshot(campaign_id, "pre-restore")
        atomic_write(self._dir(campaign_id) / "state.json", _checked_dump(state))
        campaign = campaign.model_copy(
            update={
                "version": campaign.version + 1,
                "updated_at": self.now(),
                "schema_version": SCHEMA_VERSION,
            }
        )
        self._write_campaign(campaign)
        return campaign


def _dump(model: BaseModel) -> bytes:
    return model.model_dump_json().encode()


def _checked_dump(state: GameState) -> bytes:
    """Never write what could not be read back: the JSON is re-validated strictly, which
    also re-checks every invariant after in-place changes."""
    data = _dump(state)
    GameState.model_validate_json(data, strict=True)
    return data


class SettingsRepository:
    """User world profiles (FP-104), legacy `saves/settings/`: `world-profiles/<id>.json`.
    Deleting moves the file to `trash/world-profiles/`."""

    def __init__(
        self, data_dir: Path, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self.directory = data_dir / "world-profiles"
        self.trash = data_dir / "trash" / "world-profiles"
        self.now = now

    def _path(self, profile_id: str) -> Path:
        return safe_path(self.directory, profile_id, suffix=".json")

    def list_profiles(self) -> list[StartProfile]:
        found = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                found.append(StartProfile.model_validate_json(path.read_bytes(), strict=True))
            except ValidationError as e:
                log.warning("world_profile_unreadable", extra={"path": str(path), "error": str(e)})
        return found

    def get(self, profile_id: str) -> StartProfile | None:
        path = self._path(profile_id)
        if not path.is_file():
            return None
        try:
            return StartProfile.model_validate_json(path.read_bytes(), strict=True)
        except ValidationError as e:
            raise AppError(
                ErrorCode.CAMPAIGN_CORRUPT, 500, "World profile is corrupt", str(e)[:200]
            ) from e

    def save(self, profile: StartProfile) -> None:
        data = _dump(profile)
        StartProfile.model_validate_json(data, strict=True)
        atomic_write(self._path(profile.profile.id), data)

    def delete(self, profile_id: str) -> None:
        path = self._path(profile_id)
        if not path.is_file():
            raise _not_found(f"world profile {profile_id!r}")
        stamp = self.now().strftime("%Y%m%dt%H%M%S%fz")
        move(path, safe_path(self.trash, f"{profile_id}-{stamp}"[:64], suffix=".json"))
