"""Campaign rules and game master tools (FP-105, FP-167, FP-162, FP-161, FP-166)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import PlainTextResponse

from app.api.v1.deps import campaigns
from app.application.campaign_service import CampaignService
from app.application.game_master import (
    ActorPatch,
    AdminResult,
    AdminTool,
    Export,
    GameMaster,
    NpcInfo,
    export,
    export_markdown,
)
from app.core.errors import responses
from app.domain.characters.actor import Actor
from app.domain.ids import ID_PATTERN
from app.domain.rules.campaign import CampaignRules
from app.domain.story.quests import Quest

router = APIRouter(prefix="/campaigns/{campaign_id}", tags=["game master"])
CampaignId = Annotated[str, Path(pattern=ID_PATTERN)]
ActorId = Annotated[str, Path(pattern=ID_PATTERN)]
QuestId = Annotated[str, Path(pattern=ID_PATTERN)]


def game_master(service: Annotated[CampaignService, Depends(campaigns)]) -> GameMaster:
    return GameMaster(service)


Master = Annotated[GameMaster, Depends(game_master)]


@router.get("/rules", summary="Campaign rules", responses=responses(404))
def get_rules(master: Master, campaign_id: CampaignId) -> CampaignRules:
    return master.rules(campaign_id)


@router.put(
    "/rules",
    summary="Change the campaign rules",
    description="FP-105: replaces this campaign's rules (bounds, intervals, switches). "
    "`game_master_mode` unlocks the game master tools; `rp_mode` (legacy `/rp`, FP-167) "
    "turns off event extraction, plausibility, random events, NPC turns and plot prompts. "
    "There are no provider or secret fields.",
    responses=responses(404, 409, 422),
)
async def put_rules(master: Master, campaign_id: CampaignId, rules: CampaignRules) -> CampaignRules:
    return await master.set_rules(campaign_id, rules)


@router.post(
    "/admin/commands",
    summary="Run a game master tool",
    description="FP-162 (legacy cheats `/awardxp`, `/heal`, `/kill`, `/incapacitate`, "
    "`/setlevel`, `/needbars`, `/refill_needs`, `/teleport`, `/time`, `/import_item`, "
    "`/set_last_seen`, `/respec_skills`, `/respec_abilities`; `teleport_thing` = legacy "
    "POST /api/things/:id/teleport). `advance_time` resolves events that come due, like "
    "travel. Needs the game master mode (403). Validated like every other change; an "
    "`admin` history entry records it.",
    responses=responses(403, 404, 409, 422, 503),
)
async def run_tool(master: Master, campaign_id: CampaignId, tool: AdminTool) -> AdminResult:
    return await master.run(campaign_id, tool)


@router.put(
    "/npcs/{actor_id}",
    summary="Edit an NPC",
    description="FP-050: description, faction, needs, dispositions, memories, goals and more; "
    "only the fields sent change, everything is validated. Needs the game master mode (403).",
    responses=responses(403, 404, 409, 422),
)
async def edit_npc(
    master: Master, campaign_id: CampaignId, actor_id: ActorId, patch: ActorPatch
) -> Actor:
    return await master.edit_npc(campaign_id, actor_id, patch)


@router.put(
    "/quests/{quest_id}",
    summary="Edit a quest",
    description="FP-143 (legacy quest editor): name, giver, texts, secret notes, objectives and "
    "rewards as a whole; references are checked (422). Needs the game master mode (403).",
    responses=responses(403, 404, 409, 422),
)
async def edit_quest(
    master: Master, campaign_id: CampaignId, quest_id: QuestId, quest: Quest
) -> Quest:
    return await master.edit_quest(campaign_id, quest_id, quest)


@router.get(
    "/admin/npcs",
    summary="Every NPC and where it is",
    description="FP-161 (legacy `/list_npcs`, `/locate`): true locations, hidden ones too. "
    "Needs the game master mode (403).",
    responses=responses(403, 404),
)
def list_npcs(master: Master, campaign_id: CampaignId) -> list[NpcInfo]:
    return master.npcs(campaign_id)


@router.get(
    "/export",
    summary="Export the story",
    description="FP-166 (legacy `/export_history`, `/scene_summaries`): the history and the "
    "scene summaries as JSON, or the story as Markdown (`format=markdown`).",
    responses={**responses(404), 200: {"content": {"text/markdown": {}}}},
    response_model=Export,
)
def export_story(
    service: Annotated[CampaignService, Depends(campaigns)],
    campaign_id: CampaignId,
    format: Annotated[Literal["json", "markdown"], Query()] = "json",
) -> Export | PlainTextResponse:
    state = service.state(campaign_id)
    if format == "markdown":
        return PlainTextResponse(export_markdown(state), media_type="text/markdown")
    return export(state)
