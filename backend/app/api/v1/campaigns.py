from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, Field

from app.api.v1.deps import campaigns
from app.application.campaign_service import (
    CampaignService,
    EquipRequest,
    NewCampaign,
    NewCampaignResult,
    NewExitRequest,
    RegionView,
    SceneView,
)
from app.core.errors import responses
from app.domain.characters.actor import Actor
from app.domain.fields import Name
from app.domain.ids import ID_PATTERN, Id
from app.domain.story.history import HistoryEntry
from app.domain.story.quests import Quest
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.persistence.repository import Campaign, SnapshotInfo

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
Service = Annotated[CampaignService, Depends(campaigns)]
CampaignId = Annotated[str, Path(pattern=ID_PATTERN)]
EntityId = Annotated[str, Path(pattern=ID_PATTERN)]


class CampaignPatch(BaseModel):
    name: Name


class MoveRequest(BaseModel):
    exit_id: Id
    companion_ids: list[Id] = Field(
        default=[], max_length=10, description="Characters here who come along (not party)."
    )


@router.get("", summary="List campaigns", description="Most recently played first (NF-06).")
def list_campaigns(service: Service) -> list[Campaign]:
    return service.list_campaigns()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Start a new game",
    description="Creates a campaign from a world profile and a character (FP-047): validates "
    "point spending, generates the start region and location and the intro (FP-027) with "
    "three AI calls. Nothing is stored when a step fails.",
    responses=responses(404, 422, 429, 502, 503),
)
async def create_campaign(service: Service, request: NewCampaign) -> NewCampaignResult:
    return await service.create(request)


@router.get("/{campaign_id}", summary="Get campaign metadata", responses=responses(404, 500))
def get_campaign(service: Service, campaign_id: CampaignId) -> Campaign:
    return service.get(campaign_id)


@router.patch("/{campaign_id}", summary="Rename a campaign", responses=responses(404, 422))
def rename_campaign(service: Service, campaign_id: CampaignId, patch: CampaignPatch) -> Campaign:
    return service.rename(campaign_id, patch.name)


@router.delete(
    "/{campaign_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a campaign",
    description="Moves the whole campaign to the trash; nothing is hard-deleted.",
    responses=responses(404, 409),
)
async def delete_campaign(service: Service, campaign_id: CampaignId) -> None:
    await service.delete(campaign_id)


@router.get("/{campaign_id}/snapshots", summary="List snapshots", responses=responses(404))
def list_snapshots(service: Service, campaign_id: CampaignId) -> list[SnapshotInfo]:
    return service.snapshots(campaign_id)


@router.post(
    "/{campaign_id}/snapshots",
    status_code=status.HTTP_201_CREATED,
    summary="Create a snapshot",
    description="Copies the current state (reason `manual`); old snapshots rotate to the trash.",
    responses=responses(404, 409),
)
async def create_snapshot(service: Service, campaign_id: CampaignId) -> SnapshotInfo:
    return await service.snapshot(campaign_id)


@router.post(
    "/{campaign_id}/snapshots/{snapshot_id}/restore",
    summary="Restore a snapshot",
    description="The current state is snapshotted first (`pre-restore`), so this is reversible.",
    responses=responses(404, 409, 500),
)
async def restore_snapshot(
    service: Service, campaign_id: CampaignId, snapshot_id: EntityId
) -> Campaign:
    return await service.restore(campaign_id, snapshot_id)


@router.get(
    "/{campaign_id}/scene",
    summary="Current scene",
    description="Location, region, player, present characters, things and exits.",
    responses=responses(404, 409),
)
def get_scene(service: Service, campaign_id: CampaignId) -> SceneView:
    return service.scene(campaign_id)


@router.get("/{campaign_id}/player", summary="The player character", responses=responses(404))
def get_player(service: Service, campaign_id: CampaignId) -> Actor:
    return service.scene(campaign_id).player


@router.get(
    "/{campaign_id}/locations/{location_id}", summary="Get a location", responses=responses(404)
)
def get_location(service: Service, campaign_id: CampaignId, location_id: EntityId) -> Location:
    return service.location(campaign_id, location_id)


@router.get(
    "/{campaign_id}/regions/{region_id}",
    summary="Get a region and its locations",
    responses=responses(404),
)
def get_region(service: Service, campaign_id: CampaignId, region_id: EntityId) -> RegionView:
    return service.region(campaign_id, region_id)


@router.get("/{campaign_id}/quests", summary="Quest journal", responses=responses(404))
def get_quests(service: Service, campaign_id: CampaignId) -> list[Quest]:
    return service.quests(campaign_id)


@router.get(
    "/{campaign_id}/history",
    summary="Recent history",
    description="The last `limit` entries, oldest first. Entries of kind `move` have no text; "
    "the client renders them from `location_id`.",
    responses=responses(404),
)
def get_history(
    service: Service, campaign_id: CampaignId, limit: Annotated[int, Query(ge=1, le=500)] = 50
) -> list[HistoryEntry]:
    return service.history(campaign_id, limit)


@router.post(
    "/{campaign_id}/move",
    summary="Move through an exit",
    description="Only exits of the current location (FP-064). An unexplored destination is "
    "generated first (FP-062, 1-2 AI calls); party members come along; time advances by the "
    "travel time. An invalid exit changes nothing (422).",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def move(service: Service, campaign_id: CampaignId, request: MoveRequest) -> SceneView:
    return await service.move(campaign_id, request.exit_id, request.companion_ids)


@router.post(
    "/{campaign_id}/exits",
    status_code=status.HTTP_201_CREATED,
    summary="Create an exit",
    description="Manual exit between two locations (FP-063). A two-way exit also gets its "
    "reverse edge (unless it leads to an unexplored stub). Returns the created exits.",
    responses=responses(404, 409, 422),
)
async def create_exit(
    service: Service, campaign_id: CampaignId, request: NewExitRequest
) -> list[Exit]:
    return await service.add_exit(campaign_id, request)


@router.delete(
    "/{campaign_id}/exits/{exit_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an exit",
    description="A two-way exit is removed together with its reverse edge.",
    responses=responses(404, 409),
)
async def delete_exit(service: Service, campaign_id: CampaignId, exit_id: EntityId) -> None:
    await service.remove_exit(campaign_id, exit_id)


@router.post(
    "/{campaign_id}/player/equip",
    summary="Equip an item",
    description="An inventory item with a gear slot type (FP-043). Without `slot` the first "
    "free slot of its type is used, else the first one is replaced. Health keeps its ratio.",
    responses=responses(404, 409, 422),
)
async def equip(service: Service, campaign_id: CampaignId, request: EquipRequest) -> Actor:
    return await service.equip(campaign_id, request, wear=True)


@router.post(
    "/{campaign_id}/player/unequip",
    summary="Unequip an item",
    description="The item stays in the inventory (`slot` is ignored).",
    responses=responses(404, 409, 422),
)
async def unequip(service: Service, campaign_id: CampaignId, request: EquipRequest) -> Actor:
    return await service.equip(campaign_id, request, wear=False)
