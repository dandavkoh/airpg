from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.api.v1.deps import profiles
from app.application import world_profiles as service
from app.application.world_profiles import WorldProfileEntry, WorldProfileList
from app.core.errors import responses
from app.domain.ids import ID_PATTERN
from app.domain.world.profile import StartProfile
from app.persistence.repository import SettingsRepository

router = APIRouter(prefix="/world-profiles", tags=["world profiles"])
Repo = Annotated[SettingsRepository, Depends(profiles)]
ProfileId = Annotated[str, Path(pattern=ID_PATTERN)]


@router.get("", summary="List world profiles", description="Shipped (read-only) and own ones.")
def list_profiles(repo: Repo) -> WorldProfileList:
    return service.list_profiles(repo)


@router.get("/{profile_id}", summary="Get a world profile", responses=responses(404))
def get_profile(repo: Repo, profile_id: ProfileId) -> WorldProfileEntry:
    return service.entry(repo, profile_id)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a world profile",
    description="World profile with calendar and start time (FP-076, FP-104). The id must "
    "not exist yet; shipped ids are taken.",
    responses=responses(409, 422),
)
def create_profile(repo: Repo, profile: StartProfile) -> WorldProfileEntry:
    return service.create(repo, profile)


@router.put(
    "/{profile_id}",
    summary="Replace a world profile",
    description="Own profiles only; shipped ones are read-only (409).",
    responses=responses(404, 409, 422),
)
def update_profile(repo: Repo, profile_id: ProfileId, profile: StartProfile) -> WorldProfileEntry:
    return service.update(repo, profile_id, profile)


@router.delete(
    "/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a world profile",
    description="Moves the file to the trash. Shipped profiles cannot be deleted (409).",
    responses=responses(404, 409),
)
def delete_profile(repo: Repo, profile_id: ProfileId) -> None:
    service.delete(repo, profile_id)
