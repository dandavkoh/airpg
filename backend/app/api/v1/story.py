"""Lorebooks, story tools, plot notes and world editing (FP-075, FP-094, FP-024, FP-074)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel

from app.api.v1.deps import campaigns
from app.application.campaign_service import CampaignService
from app.application.story_tools import (
    LocationPatch,
    LorebookImport,
    LorebookSummary,
    MysteryView,
    Page,
    RegionPatch,
    StoryTools,
)
from app.core.errors import responses
from app.domain.ids import ID_PATTERN
from app.domain.story.history import SceneSummary
from app.domain.story.lorebooks import Lorebook
from app.domain.story.plot import PlotNotes
from app.domain.world.location import Location
from app.domain.world.region import Region
from app.domain.world.scheduled_events import ScheduledEvent

router = APIRouter(prefix="/campaigns/{campaign_id}", tags=["story"])
CampaignId = Annotated[str, Path(pattern=ID_PATTERN)]
EntityId = Annotated[str, Path(pattern=ID_PATTERN)]
Search = Annotated[str | None, Query(max_length=200, description="Text to search for.")]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=200)]


def story_tools(service: Annotated[CampaignService, Depends(campaigns)]) -> StoryTools:
    return StoryTools(service)


Tools = Annotated[StoryTools, Depends(story_tools)]


class Enabled(BaseModel):
    enabled: bool


@router.get("/lorebooks", summary="Lorebooks of the campaign", responses=responses(404))
def list_lorebooks(tools: Tools, campaign_id: CampaignId) -> list[LorebookSummary]:
    return tools.lorebooks(campaign_id)


@router.post(
    "/lorebooks",
    status_code=status.HTTP_201_CREATED,
    summary="Import a lorebook",
    description="FP-075: a SillyTavern world info export. Enabled entries reach every prompt "
    "of the campaign when a key occurs as a whole word in the scene (action, place, region, "
    "characters present), constant ones always, within `CampaignRules.lore_tokens` (2000).",
    responses=responses(404, 409, 422),
)
async def import_lorebook(
    tools: Tools, campaign_id: CampaignId, request: LorebookImport
) -> LorebookSummary:
    return await tools.import_lorebook(campaign_id, request)


@router.get(
    "/lorebooks/{lorebook_id}", summary="A lorebook with its entries", responses=responses(404)
)
def get_lorebook(tools: Tools, campaign_id: CampaignId, lorebook_id: EntityId) -> Lorebook:
    return tools.lorebook(campaign_id, lorebook_id)


@router.put(
    "/lorebooks/{lorebook_id}/enabled",
    summary="Switch a lorebook on or off",
    responses=responses(404, 409, 422),
)
async def enable_lorebook(
    tools: Tools, campaign_id: CampaignId, lorebook_id: EntityId, body: Enabled
) -> LorebookSummary:
    return await tools.enable_lorebook(campaign_id, lorebook_id, body.enabled)


@router.delete(
    "/lorebooks/{lorebook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a lorebook",
    description="Earlier snapshots of the campaign keep it.",
    responses=responses(404, 409, 422),
)
async def remove_lorebook(tools: Tools, campaign_id: CampaignId, lorebook_id: EntityId) -> None:
    await tools.remove_lorebook(campaign_id, lorebook_id)


@router.get(
    "/story/mysteries",
    summary="Mystery threads and boxes",
    description="FP-093/FP-094: private narrator notes, so the game master mode is needed (403).",
    responses=responses(403, 404),
)
def mysteries(tools: Tools, campaign_id: CampaignId, q: Search = None) -> MysteryView:
    return tools.mysteries(campaign_id, q)


@router.get("/story/scenes", summary="Scene summaries", responses=responses(404))
def scenes(
    tools: Tools, campaign_id: CampaignId, q: Search = None, offset: Offset = 0, limit: Limit = 50
) -> Page[SceneSummary]:
    return tools.scenes(campaign_id, q, offset, limit)


@router.get("/story/scheduled", summary="Scheduled events", responses=responses(404))
def scheduled(
    tools: Tools, campaign_id: CampaignId, q: Search = None, offset: Offset = 0, limit: Limit = 50
) -> Page[ScheduledEvent]:
    return tools.scheduled(campaign_id, q, offset, limit)


@router.get(
    "/story/plot",
    summary="Plot notes",
    description="FP-024/FP-161 (`/plot_analysis`): the background plot notes for the narrator. "
    "Needs the game master mode (403).",
    responses=responses(403, 404),
)
def plot(tools: Tools, campaign_id: CampaignId) -> PlotNotes:
    return tools.plot(campaign_id)


@router.put(
    "/locations/{location_id}",
    summary="Edit a location",
    description="FP-074: only the fields sent change; `region_id` moves it to another region. "
    "Checked like any other change. Needs the game master mode (403).",
    responses=responses(403, 404, 409, 422),
)
async def edit_location(
    tools: Tools, campaign_id: CampaignId, location_id: EntityId, patch: LocationPatch
) -> Location:
    return await tools.edit_location(campaign_id, location_id, patch)


@router.delete(
    "/locations/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a location",
    description="FP-074: with its exits both ways and the things lying there; refused (422) "
    "where the player or anyone else is. Earlier snapshots keep it. Needs the game master "
    "mode (403).",
    responses=responses(403, 404, 409, 422),
)
async def delete_location(tools: Tools, campaign_id: CampaignId, location_id: EntityId) -> None:
    await tools.delete_location(campaign_id, location_id)


@router.put(
    "/regions/{region_id}",
    summary="Edit a region",
    description="FP-074: only the fields sent change; the entrance must lie in the region. "
    "Needs the game master mode (403).",
    responses=responses(403, 404, 409, 422),
)
async def edit_region(
    tools: Tools, campaign_id: CampaignId, region_id: EntityId, patch: RegionPatch
) -> Region:
    return await tools.edit_region(campaign_id, region_id, patch)
