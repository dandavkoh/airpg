from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel

from app.ai.schemas.world_profile import ProfileSection
from app.api.v1.deps import campaigns, profiles
from app.application import world_profiles as service
from app.application.campaign_service import CampaignService
from app.application.world_profiles import CharacterCheck, WorldProfileEntry, WorldProfileList
from app.core.errors import responses
from app.domain.characters.spec import CharacterSpec
from app.domain.content import default_calendar
from app.domain.fields import Text
from app.domain.ids import ID_PATTERN
from app.domain.world.calendar import Calendar
from app.domain.world.profile import StartProfile, WorldProfile
from app.persistence.repository import SettingsRepository

router = APIRouter(prefix="/world-profiles", tags=["world profiles"])
Repo = Annotated[SettingsRepository, Depends(profiles)]
ProfileId = Annotated[str, Path(pattern=ID_PATTERN)]


@router.get("", summary="List world profiles", description="Shipped (read-only) and own ones.")
def list_profiles(repo: Repo) -> WorldProfileList:
    return service.list_profiles(repo)


@router.get(
    "/calendar/default",
    summary="Default calendar",
    description="The Gregorian calendar, a starting point for a world profile (FP-070).",
)
def get_default_calendar() -> Calendar:
    return default_calendar()


@router.post(
    "/calendar/generate",
    summary="Generate a calendar",
    description="One AI call: a calendar that fits the given world profile (FP-070). Nothing "
    "is stored; put it into a world profile to keep it.",
    responses=responses(422, 429, 502, 503),
)
async def generate_calendar(
    service: Annotated[CampaignService, Depends(campaigns)], world: WorldProfile
) -> Calendar:
    return await service.generate_calendar(world)


class SectionRequest(BaseModel):
    profile: WorldProfile
    instructions: Text = ""


@router.post(
    "/generate/{section}",
    summary="Draft a profile section",
    description="One AI call (FP-150): the given profile with the fields of one editor section "
    "(`general`, `story`, `player`, `factions`) drafted after the free-text `instructions`; "
    "numbers and the other sections stay. Nothing is stored. Drafted factions replace "
    "`default_factions`.",
    responses=responses(422, 429, 502, 503),
)
async def generate_section(
    service: Annotated[CampaignService, Depends(campaigns)],
    section: ProfileSection,
    body: SectionRequest,
) -> WorldProfile:
    return await service.generate_profile_section(body.profile, section, body.instructions)


@router.get("/{profile_id}", summary="Get a world profile", responses=responses(404))
def get_profile(repo: Repo, profile_id: ProfileId) -> WorldProfileEntry:
    return service.entry(repo, profile_id)


@router.post(
    "/{profile_id}/character-check",
    summary="Check a character",
    description="The player character a new game from this profile would create (FP-047): "
    "attributes and skills with their values, free points and bounds. Stores nothing; the same "
    "rules as `POST /campaigns`. A broken rule is a 422 whose `errors` name the field.",
    responses=responses(404, 422),
)
def check_character(
    repo: Repo,
    game: Annotated[CampaignService, Depends(campaigns)],
    profile_id: ProfileId,
    character: CharacterSpec,
) -> CharacterCheck:
    return service.check_character(repo, profile_id, character, game.rules)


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
