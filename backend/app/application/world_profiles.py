"""World profiles (FP-076, FP-104, NF-13): shipped start profiles plus user profiles.

Shipped profiles are read-only; user profiles cannot reuse their ids.
"""

from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode
from app.domain.content import start_profiles
from app.domain.world.profile import StartProfile
from app.persistence.repository import SettingsRepository


class WorldProfileEntry(StartProfile):
    builtin: bool


class WorldProfileList(BaseModel):
    profiles: list[WorldProfileEntry]


def _conflict(detail: str) -> AppError:
    return AppError(ErrorCode.CONFLICT, 409, "Conflict", detail)


def list_profiles(repo: SettingsRepository) -> WorldProfileList:
    shipped = [WorldProfileEntry(**p.model_dump(), builtin=True) for p in start_profiles().values()]
    stored = [WorldProfileEntry(**p.model_dump(), builtin=False) for p in repo.list_profiles()]
    return WorldProfileList(profiles=shipped + stored)


def get_profile(repo: SettingsRepository, profile_id: str) -> StartProfile:
    found = start_profiles().get(profile_id) or repo.get(profile_id)
    if found is None:
        raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"world profile {profile_id!r}")
    return found


def entry(repo: SettingsRepository, profile_id: str) -> WorldProfileEntry:
    profile = get_profile(repo, profile_id)
    return WorldProfileEntry(**profile.model_dump(), builtin=profile_id in start_profiles())


def create(repo: SettingsRepository, profile: StartProfile) -> WorldProfileEntry:
    profile_id = profile.profile.id
    if profile_id in start_profiles() or repo.get(profile_id) is not None:
        raise _conflict(f"world profile {profile_id!r} exists")
    repo.save(profile)
    return WorldProfileEntry(**profile.model_dump(), builtin=False)


def update(repo: SettingsRepository, profile_id: str, profile: StartProfile) -> WorldProfileEntry:
    if profile_id in start_profiles():
        raise _conflict("shipped world profiles are read-only; create a copy")
    if profile.profile.id != profile_id:
        raise AppError(ErrorCode.VALIDATION_ERROR, 422, "Validation failed", "id mismatch")
    if repo.get(profile_id) is None:
        raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"world profile {profile_id!r}")
    repo.save(profile)
    return WorldProfileEntry(**profile.model_dump(), builtin=False)


def delete(repo: SettingsRepository, profile_id: str) -> None:
    if profile_id in start_profiles():
        raise _conflict("shipped world profiles cannot be deleted")
    repo.delete(profile_id)
