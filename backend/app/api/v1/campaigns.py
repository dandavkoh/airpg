from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import BaseModel, Field

from app.ai.schemas.changes import TrackerChange
from app.api.v1.deps import campaigns
from app.api.v1.progress import Hub, ProgressId, unless_disconnected
from app.application.barter_service import SessionView, TradeResult
from app.application.campaign_service import (
    CalendarView,
    CampaignService,
    EquipRequest,
    NewCampaign,
    NewCampaignResult,
    NewExitRequest,
    RegionView,
    SceneView,
    Standing,
    ThingView,
)
from app.application.character_sheet import CharacterSheet
from app.application.crafting_service import Conversion, CraftOutcome, CraftRequest, OpenResult
from app.application.relationships import RelationshipGraph, relationship_graph
from app.application.world_news import WorldNews, world_news
from app.core.errors import responses
from app.domain.characters.abilities import Selection
from app.domain.characters.actor import Ability, Actor, PointPools
from app.domain.characters.spells import SpellText
from app.domain.characters.status_effects import StatusText
from app.domain.commands import Holder
from app.domain.fields import Name
from app.domain.ids import ID_PATTERN, Id
from app.domain.items.barter import Line
from app.domain.story.factions import Faction
from app.domain.story.history import HistoryEntry
from app.domain.story.quests import Quest
from app.domain.story.trackers import Tracker
from app.domain.world.calendar import Calendar
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.maps import RegionMap, WorldMap
from app.domain.world.routes import Route
from app.domain.world.scheduled_events import ScheduledEvent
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
    "four AI calls (start region, starting kit, start location, intro; one more when the world "
    "profile wants new factions). Nothing is stored when a step fails. With `progress_id` "
    "the steps can be followed (TI-14). Closing the request cancels the generation; nothing is "
    "stored then either.",
    responses=responses(404, 422, 429, 502, 503),
)
async def create_campaign(
    service: Service,
    progress: Hub,
    http: Request,
    request: NewCampaign,
    progress_id: ProgressId = None,
) -> NewCampaignResult:
    with progress.track(progress_id):
        return await unless_disconnected(http, service.create(request))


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


@router.delete(
    "/{campaign_id}/snapshots/{snapshot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a snapshot",
    description="Moves the snapshot to the trash; the game itself is unchanged.",
    responses=responses(404, 409),
)
async def delete_snapshot(service: Service, campaign_id: CampaignId, snapshot_id: EntityId) -> None:
    await service.delete_snapshot(campaign_id, snapshot_id)


@router.get(
    "/{campaign_id}/scene",
    summary="Current scene",
    description="Location, region, player, present characters, things, exits, time of day "
    "and local weather.",
    responses=responses(404, 409),
)
def get_scene(service: Service, campaign_id: CampaignId) -> SceneView:
    return service.scene(campaign_id)


class PartyRequest(BaseModel):
    actor_id: Id


class StandingRequest(BaseModel):
    value: int = Field(ge=-1000, le=1000)


@router.get("/{campaign_id}/party", summary="Party members", responses=responses(404))
def get_party(service: Service, campaign_id: CampaignId) -> list[Actor]:
    return service.party(campaign_id)


@router.post(
    "/{campaign_id}/party",
    summary="Add a party member",
    description="An NPC at the player's location joins the party (FP-041).",
    responses=responses(404, 409, 422),
)
async def add_party_member(
    service: Service, campaign_id: CampaignId, request: PartyRequest
) -> list[Actor]:
    return await service.set_party_member(campaign_id, request.actor_id, True)


@router.delete(
    "/{campaign_id}/party/{actor_id}",
    summary="Remove a party member",
    responses=responses(404, 409, 422),
)
async def remove_party_member(
    service: Service, campaign_id: CampaignId, actor_id: EntityId
) -> list[Actor]:
    return await service.set_party_member(campaign_id, actor_id, False)


@router.get("/{campaign_id}/factions", summary="Factions", responses=responses(404))
def get_factions(service: Service, campaign_id: CampaignId) -> list[Faction]:
    return service.factions(campaign_id)


@router.post(
    "/{campaign_id}/factions",
    status_code=status.HTTP_201_CREATED,
    summary="Add a faction",
    description="FP-092. Relations must name existing factions.",
    responses=responses(404, 409, 422),
)
async def add_faction(service: Service, campaign_id: CampaignId, faction: Faction) -> Faction:
    return await service.add_faction(campaign_id, faction)


@router.put(
    "/{campaign_id}/factions/{faction_id}",
    summary="Replace a faction",
    responses=responses(404, 409, 422),
)
async def update_faction(
    service: Service, campaign_id: CampaignId, faction_id: EntityId, faction: Faction
) -> Faction:
    return await service.update_faction(campaign_id, faction_id, faction)


@router.delete(
    "/{campaign_id}/factions/{faction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an unused faction",
    description="Refused (422) while characters, places, standings or relations refer to it.",
    responses=responses(404, 409, 422),
)
async def delete_faction(service: Service, campaign_id: CampaignId, faction_id: EntityId) -> None:
    await service.remove_faction(campaign_id, faction_id)


@router.put(
    "/{campaign_id}/player/factions/{faction_id}/standing",
    summary="Set the player's standing with a faction",
    description="FP-046 (legacy PUT /api/player/factions/:id/standing).",
    responses=responses(404, 409, 422),
)
async def set_standing(
    service: Service, campaign_id: CampaignId, faction_id: EntityId, request: StandingRequest
) -> Actor:
    return await service.set_standing(campaign_id, faction_id, request.value)


class OpenRequest(BaseModel):
    action: str = Field("", max_length=2000, description="How a locked container is opened.")


class MoveThingRequest(BaseModel):
    target: Holder = Field(description="actor (give), location (drop) or container (put in).")
    count: int = Field(1, ge=1)


class SplitRequest(BaseModel):
    count: int = Field(ge=1)


class MergeRequest(BaseModel):
    keep_id: Id
    merge_ids: list[Id] = Field(min_length=1, max_length=20)


@router.post(
    "/{campaign_id}/craft",
    summary="Craft, process, salvage or harvest",
    description="Two AI calls: plausibility and check, then the result for the rolled degree "
    "(FP-083). Inputs must be within reach, unequipped and, if containers, empty.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def craft(service: Service, campaign_id: CampaignId, request: CraftRequest) -> CraftOutcome:
    return await service.craft(campaign_id, request)


@router.get("/{campaign_id}/things/{thing_id}", summary="A thing", responses=responses(404))
def get_thing(service: Service, campaign_id: CampaignId, thing_id: EntityId) -> ThingView:
    return service.thing(campaign_id, thing_id)


@router.get(
    "/{campaign_id}/things/{thing_id}/currency-conversion",
    summary="What an item is worth in currency",
    description="FP-086: value per piece times the whole stack the player carries. Nothing "
    "changes; send the answer back to `…/convert-to-currency` to confirm.",
    responses=responses(404, 422),
)
def currency_conversion(
    service: Service, campaign_id: CampaignId, thing_id: EntityId
) -> Conversion:
    return service.currency_conversion(campaign_id, thing_id)


@router.post(
    "/{campaign_id}/things/{thing_id}/convert-to-currency",
    summary="Turn an item into currency",
    description="FP-086: the whole stack goes, the player gets its value. The body is the "
    "confirmed preview; a changed stack or value is a conflict (409).",
    responses=responses(404, 409, 422),
)
async def convert_to_currency(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, expected: Conversion
) -> Conversion:
    return await service.convert_to_currency(campaign_id, thing_id, expected)


@router.post(
    "/{campaign_id}/things/{thing_id}/open",
    summary="Open a container",
    description="A locked container needs a check (one AI call); pending contents are "
    "generated once with exactly the planned names and counts (FP-082).",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def open_container(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, request: OpenRequest
) -> OpenResult:
    return await service.open_container(campaign_id, thing_id, request.action)


@router.post(
    "/{campaign_id}/things/{thing_id}/move",
    summary="Give, drop, pick up, store or take out",
    description="Moves a stack (or part of it) within reach to a character here, the "
    "location or an opened container here (FP-081, FP-082).",
    responses=responses(404, 409, 422),
)
async def move_thing(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, request: MoveThingRequest
) -> SceneView:
    return await service.move_thing(campaign_id, thing_id, request.target, request.count)


@router.post(
    "/{campaign_id}/things/{thing_id}/split",
    summary="Split a stack",
    responses=responses(404, 409, 422),
)
async def split_stack(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, request: SplitRequest
) -> SceneView:
    return await service.split_stack(campaign_id, thing_id, request.count)


class ModuleRequest(BaseModel):
    module_id: Id
    slot_type: Id | None = Field(None, description="Slot type; default: the module's type.")


class ImplantRequest(BaseModel):
    item_id: Id


@router.post(
    "/{campaign_id}/things/{thing_id}/modules",
    summary="Install a module",
    description="Into a free slot of the item's type (FP-180). Stacks give up one piece; the "
    "module moves to the item's holder; health keeps its ratio.",
    responses=responses(404, 409, 422),
)
async def install_module(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, request: ModuleRequest
) -> SceneView:
    return await service.install_module(campaign_id, thing_id, request.module_id, request.slot_type)


@router.delete(
    "/{campaign_id}/things/{thing_id}/modules/{module_id}",
    summary="Remove a module",
    responses=responses(404, 409, 422),
)
async def remove_module(
    service: Service, campaign_id: CampaignId, thing_id: EntityId, module_id: EntityId
) -> SceneView:
    return await service.remove_module(campaign_id, thing_id, module_id)


@router.post(
    "/{campaign_id}/player/implants",
    summary="Install an implant",
    description="An inventory item with an implant slot goes into the body slot (FP-181).",
    responses=responses(404, 409, 422),
)
async def install_implant(
    service: Service, campaign_id: CampaignId, request: ImplantRequest
) -> Actor:
    return await service.set_implant(campaign_id, request.item_id, True)


@router.delete(
    "/{campaign_id}/player/implants/{item_id}",
    summary="Remove an implant",
    responses=responses(404, 409, 422),
)
async def remove_implant(service: Service, campaign_id: CampaignId, item_id: EntityId) -> Actor:
    return await service.set_implant(campaign_id, item_id, False)


@router.post(
    "/{campaign_id}/things/merge",
    summary="Merge stacks",
    description="Stacks of the same thing in the same place become one (FP-081).",
    responses=responses(404, 409, 422),
)
async def merge_stacks(
    service: Service, campaign_id: CampaignId, request: MergeRequest
) -> SceneView:
    return await service.merge_stacks(campaign_id, request.keep_id, request.merge_ids)


class HaggleRequest(BaseModel):
    offer: str = Field(min_length=1, max_length=2000)


class TradeRequest(BaseModel):
    player_items: list[Line] = Field(
        default=[], max_length=50, description="What the player sells."
    )
    merchant_items: list[Line] = Field(
        default=[], max_length=50, description="What the player buys."
    )
    accept_shortfall: bool = Field(
        False, description="Accept that the merchant pays less than owed (all they have)."
    )


@router.post(
    "/{campaign_id}/npcs/{npc_id}/trade",
    summary="Start bartering",
    description="Prices with one AI call; once a game day the stock is refreshed (FP-084). "
    "The session is stored with the campaign and expires after 60 game minutes.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def start_trade(service: Service, campaign_id: CampaignId, npc_id: EntityId) -> SessionView:
    return await service.start_trade(campaign_id, npc_id)


@router.get(
    "/{campaign_id}/trade/{session_id}",
    summary="A barter session",
    responses=responses(404),
)
def get_trade(service: Service, campaign_id: CampaignId, session_id: EntityId) -> SessionView:
    return service.trade(campaign_id, session_id)


@router.post(
    "/{campaign_id}/trade/{session_id}/haggle",
    summary="Haggle",
    description="An opposed trade-skill roll, then one AI call reprices (or ends) the trade.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def haggle(
    service: Service, campaign_id: CampaignId, session_id: EntityId, request: HaggleRequest
) -> SessionView:
    return await service.haggle(campaign_id, session_id, request.offer)


@router.post(
    "/{campaign_id}/trade/{session_id}/commit",
    summary="Complete a trade",
    description="Atomic: items change hands and currency is settled, never below zero; a "
    "merchant short of currency needs `accept_shortfall` (422 `merchant_insufficient_funds`).",
    responses=responses(404, 409, 422),
)
async def commit_trade(
    service: Service, campaign_id: CampaignId, session_id: EntityId, request: TradeRequest
) -> TradeResult:
    return await service.commit_trade(
        campaign_id,
        session_id,
        request.player_items,
        request.merchant_items,
        request.accept_shortfall,
    )


@router.post(
    "/{campaign_id}/trade/{session_id}/conclude",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="End a barter session without trading",
    responses=responses(404, 409, 422),
)
async def conclude_trade(service: Service, campaign_id: CampaignId, session_id: EntityId) -> None:
    await service.conclude_trade(campaign_id, session_id)


@router.get(
    "/{campaign_id}/scheduled-events",
    summary="Scheduled events",
    description="Pending, resolved and skipped events in due order (FP-072). Resolution "
    "summaries are game-master information; clients decide what to show.",
    responses=responses(404),
)
def get_scheduled_events(service: Service, campaign_id: CampaignId) -> list[ScheduledEvent]:
    return service.scheduled_events(campaign_id)


@router.get(
    "/{campaign_id}/calendar",
    summary="Calendar and current date",
    description="The campaign's calendar (names in the campaign language) and the current "
    "date as indices into it (FP-070); clients format the date from both.",
    responses=responses(404),
)
def get_calendar(service: Service, campaign_id: CampaignId) -> CalendarView:
    return service.calendar(campaign_id)


@router.put(
    "/{campaign_id}/calendar",
    summary="Replace the calendar",
    description="FP-070 (legacy PUT /api/calendar): the current day keeps its place in time "
    "under the new calendar. Needs the game master mode (403); a calendar without a season "
    "that a region's weather or an NPC routine uses is 422.",
    responses=responses(403, 404, 409, 422),
)
async def set_calendar(
    service: Service, campaign_id: CampaignId, calendar: Calendar
) -> CalendarView:
    return await service.set_calendar(campaign_id, calendar)


@router.get(
    "/{campaign_id}/actors/{actor_id}",
    summary="A character",
    description="Including routine and journey (NF-14); hidden characters are 404.",
    responses=responses(404),
)
def get_actor(service: Service, campaign_id: CampaignId, actor_id: EntityId) -> Actor:
    return service.actor(campaign_id, actor_id)


@router.get(
    "/{campaign_id}/actors/{actor_id}/points",
    summary="Free and total attribute and skill points",
    description="FP-033: derived on the server from the campaign's formulas (legacy point "
    "totals of the character sheet and the NPC view); hidden characters are 404.",
    responses=responses(404),
)
def get_points(service: Service, campaign_id: CampaignId, actor_id: EntityId) -> PointPools:
    return service.points(campaign_id, actor_id)


@router.get("/{campaign_id}/player", summary="The player character", responses=responses(404))
def get_player(service: Service, campaign_id: CampaignId) -> Actor:
    return service.scene(campaign_id).player


@router.get(
    "/{campaign_id}/player/sheet",
    summary="The player's character sheet",
    description="FP-141: effective attributes and skills with each modifier's source, maximum "
    "health, need bars with their range and current threshold, every gear slot, the inventory "
    "with its things. All values are derived on the server.",
    responses=responses(404),
)
def get_sheet(service: Service, campaign_id: CampaignId) -> CharacterSheet:
    return service.sheet(campaign_id)


@router.get(
    "/{campaign_id}/actors/{actor_id}/sheet",
    summary="A character's sheet",
    description="FP-142 (legacy NPC view): the same derived values as the player's sheet for any "
    "visible character; hidden characters are 404.",
    responses=responses(404),
)
def get_actor_sheet(
    service: Service, campaign_id: CampaignId, actor_id: EntityId
) -> CharacterSheet:
    return service.sheet(campaign_id, actor_id)


@router.get(
    "/{campaign_id}/player/standings",
    summary="The player's faction standings",
    description="FP-046, FP-144: value and the reputation tier reached, per faction.",
    responses=responses(404),
)
def get_standings(service: Service, campaign_id: CampaignId) -> list[Standing]:
    return service.standings(campaign_id)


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


class AbilityChoice(BaseModel):
    level: int = Field(ge=1)
    selected: list[str] = Field(
        max_length=12,
        description="Exact option names: exactly `required`, or at the limit (`forget`) up to it.",
    )
    declined: list[str] = Field(default=[], max_length=12)
    forgotten: list[str] = Field(
        default=[],
        max_length=12,
        description="At the limit: one known ability to forget for each one selected.",
    )


class SpellSwap(BaseModel):
    forget_spell_id: Id | None = Field(
        description="The spell the oldest waiting one replaces; null lets the waiting one go."
    )


class AbilityEdit(BaseModel):
    name: Name = Field(description="The ability's current name (case-insensitive).")
    ability: Ability = Field(description="The ability as it should be: name, texts, type.")


class Suggestions(BaseModel):
    actions: list[str]


@router.get(
    "/{campaign_id}/player/ability-selection",
    summary="Pending ability selection",
    description="null when nothing is pending; a pending selection blocks turns and moves "
    "(409 `pending_choice`, FP-020).",
    responses=responses(404),
)
def get_ability_selection(service: Service, campaign_id: CampaignId) -> Selection | None:
    return service.ability_selection(campaign_id)


@router.post(
    "/{campaign_id}/player/ability-selection/options",
    summary="Generate ability options",
    description="One AI call for the pending level's options; no known or declined name.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def generate_ability_options(service: Service, campaign_id: CampaignId) -> Selection:
    return await service.generate_ability_options(campaign_id)


@router.post(
    "/{campaign_id}/player/ability-selection",
    summary="Choose abilities",
    description="Exactly the required number from the options of the pending level; the "
    "others are remembered as declined (FP-034). Invalid choices change nothing (422).",
    responses=responses(404, 409, 422),
)
async def choose_abilities(
    service: Service, campaign_id: CampaignId, choice: AbilityChoice
) -> Actor:
    return await service.choose_abilities(
        campaign_id, choice.level, choice.selected, choice.declined, choice.forgotten
    )


@router.post(
    "/{campaign_id}/player/abilities",
    summary="Add an ability",
    description="An ability of the player's own (FP-034). 422 `duplicate` or `ability_limit` "
    "(`max_abilities` reached).",
    responses=responses(404, 409, 422),
)
async def add_ability(service: Service, campaign_id: CampaignId, ability: Ability) -> Actor:
    return await service.add_ability(campaign_id, ability)


@router.delete(
    "/{campaign_id}/player/abilities",
    summary="Forget an ability",
    description="FP-034; below the level's count the next selection opens (unless the limit is "
    "reached). 422 `unknown_ability`.",
    responses=responses(404, 409, 422),
)
async def forget_ability(
    service: Service, campaign_id: CampaignId, name: Annotated[Name, Query()]
) -> Actor:
    return await service.forget_ability(campaign_id, name)


@router.post(
    "/{campaign_id}/player/spells",
    summary="Add a spell",
    description="A spell of the player's own (FP-182). 422 `already_known` or `spell_limit` "
    "(`max_spells` reached).",
    responses=responses(404, 409, 422),
)
async def add_spell(service: Service, campaign_id: CampaignId, text: SpellText) -> Actor:
    return await service.add_spell(campaign_id, text)


@router.delete(
    "/{campaign_id}/player/spells/{spell_id}",
    summary="Forget a spell",
    description="FP-182. 422 `unknown_reference`.",
    responses=responses(404, 409, 422),
)
async def remove_spell(service: Service, campaign_id: CampaignId, spell_id: EntityId) -> Actor:
    return await service.remove_spell(campaign_id, spell_id)


@router.post(
    "/{campaign_id}/player/spell-swap",
    summary="Answer a waiting spell",
    description="A spell learned at the limit with `forget_to_learn` waits in `pending_spells` "
    "and blocks turns (409 `pending_choice`, `spell_swap`). The oldest one replaces "
    "`forget_spell_id` or is let go. 422 `nothing_pending` or `unknown_reference`.",
    responses=responses(404, 409, 422),
)
async def swap_spell(service: Service, campaign_id: CampaignId, swap: SpellSwap) -> Actor:
    return await service.swap_spell(campaign_id, swap.forget_spell_id)


@router.put(
    "/{campaign_id}/player/abilities",
    summary="Edit an ability",
    description="Renames or rewrites one known ability (FP-034); abilities have no level, they "
    "grow with the character. 422 `unknown_ability` or `duplicate` (another known name).",
    responses=responses(404, 409, 422),
)
async def edit_ability(service: Service, campaign_id: CampaignId, edit: AbilityEdit) -> Actor:
    return await service.edit_ability(campaign_id, edit.name, edit.ability)


@router.put(
    "/{campaign_id}/player/spells/{spell_id}",
    summary="Edit a spell",
    description="Renames or rewrites one learned spell (FP-182): name, texts, mana usage; the id "
    "stays. 422 `unknown_reference` or `already_known` (another spell has the name).",
    responses=responses(404, 409, 422),
)
async def edit_spell(
    service: Service, campaign_id: CampaignId, spell_id: EntityId, text: SpellText
) -> Actor:
    return await service.edit_spell(campaign_id, spell_id, text)


@router.post(
    "/{campaign_id}/player/spells/reset",
    summary="Forget all spells",
    description="Every learned spell is dropped (FP-182); new ones are learned in the story.",
    responses=responses(404, 409),
)
async def reset_spells(service: Service, campaign_id: CampaignId) -> Actor:
    return await service.reset_spells(campaign_id)


@router.post(
    "/{campaign_id}/player/abilities/reset",
    summary="Forget all abilities",
    description="Every ability is dropped (FP-034); the ability selection opens again and "
    "blocks turns until it is made (409 `pending_choice`).",
    responses=responses(404, 409),
)
async def reset_abilities(service: Service, campaign_id: CampaignId) -> Actor:
    return await service.reset_abilities(campaign_id)


@router.post(
    "/{campaign_id}/player/points/reset",
    summary="Reset attributes and skills",
    description="Every attribute back to 10, every skill back to 1 (FP-033): all points are "
    "free to spend again. A lower maximum health only clamps the health.",
    responses=responses(404, 409),
)
async def reset_points(service: Service, campaign_id: CampaignId) -> Actor:
    return await service.reset_points(campaign_id)


@router.post(
    "/{campaign_id}/player/attributes/{attribute_id}/increase",
    summary="Spend an attribute point",
    responses=responses(404, 409, 422),
)
async def increase_attribute(
    service: Service, campaign_id: CampaignId, attribute_id: EntityId
) -> Actor:
    return await service.increase_attribute(campaign_id, attribute_id)


@router.post(
    "/{campaign_id}/player/status-effects",
    summary="Add a status effect",
    description="A status effect of the player's own (FP-038): name, description, minutes left "
    "(null = lasting); it has no modifiers. 422 `actor_dead`.",
    responses=responses(404, 409, 422),
)
async def add_status_effect(service: Service, campaign_id: CampaignId, text: StatusText) -> Actor:
    return await service.add_status_effect(campaign_id, text)


@router.put(
    "/{campaign_id}/player/status-effects/{effect_id}",
    summary="Edit a status effect",
    description="Rewrites name, description and minutes left of one of the player's status "
    "effects (FP-038); its id, modifiers and need-bar deltas stay. 422 `unknown_reference`.",
    responses=responses(404, 409, 422),
)
async def edit_status_effect(
    service: Service, campaign_id: CampaignId, effect_id: EntityId, text: StatusText
) -> Actor:
    return await service.edit_status_effect(campaign_id, effect_id, text)


@router.delete(
    "/{campaign_id}/player/status-effects/{effect_id}",
    summary="Remove a status effect",
    description="FP-038; a lower maximum health only clamps the health. 422 `unknown_reference`.",
    responses=responses(404, 409, 422),
)
async def remove_status_effect(
    service: Service, campaign_id: CampaignId, effect_id: EntityId
) -> Actor:
    return await service.remove_status_effect(campaign_id, effect_id)


@router.post(
    "/{campaign_id}/player/skills/{skill_id}/increase",
    summary="Spend a skill point",
    responses=responses(404, 409, 422),
)
async def increase_skill(service: Service, campaign_id: CampaignId, skill_id: EntityId) -> Actor:
    return await service.increase_skill(campaign_id, skill_id)


@router.post(
    "/{campaign_id}/action-suggestions",
    summary="Three action suggestions",
    description="One AI call; nothing changes (FP-015).",
    responses=responses(404, 429, 502, 503),
)
async def action_suggestions(service: Service, campaign_id: CampaignId) -> Suggestions:
    return Suggestions(actions=await service.action_suggestions(campaign_id))


class Guidance(BaseModel):
    text: str = Field(max_length=4000, description="Notes for the narrator; empty = none.")


@router.get(
    "/{campaign_id}/player/prompt-guidance",
    summary="The player's prompt guidance",
    responses=responses(404),
)
def get_guidance(service: Service, campaign_id: CampaignId) -> Guidance:
    return Guidance(text=service.guidance(campaign_id))


@router.put(
    "/{campaign_id}/player/prompt-guidance",
    summary="Set the player's prompt guidance",
    description="Free text that every prompt's game state includes (FP-025).",
    responses=responses(404, 409, 422),
)
async def set_guidance(service: Service, campaign_id: CampaignId, guidance: Guidance) -> Guidance:
    return Guidance(text=await service.set_guidance(campaign_id, guidance.text))


class FastTravelRequest(BaseModel):
    destination_id: Id
    companion_ids: list[Id] = Field(default=[], max_length=10)


class FavoriteRequest(BaseModel):
    favorite: bool


@router.get(
    "/{campaign_id}/fast-travel/preview",
    summary="Fast-travel route",
    description="Shortest known route to a visited place and its time; nothing changes "
    "(FP-065). Unknown, unvisited or unreachable destinations are 422.",
    responses=responses(404, 422),
)
def fast_travel_preview(service: Service, campaign_id: CampaignId, destination_id: Id) -> Route:
    return service.fast_travel_preview(campaign_id, destination_id)


@router.post(
    "/{campaign_id}/fast-travel",
    summary="Fast travel",
    description="Checked on the server (BUG-08): the route's time passes, party members and "
    "companions come along.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def fast_travel(
    service: Service, campaign_id: CampaignId, request: FastTravelRequest
) -> SceneView:
    return await service.fast_travel(campaign_id, request.destination_id, request.companion_ids)


@router.put(
    "/{campaign_id}/locations/{location_id}/favorite",
    summary="Mark a favorite place",
    responses=responses(404, 409, 422),
)
async def set_favorite(
    service: Service, campaign_id: CampaignId, location_id: EntityId, request: FavoriteRequest
) -> Location:
    return await service.set_favorite(campaign_id, location_id, request.favorite)


@router.get(
    "/{campaign_id}/map/region",
    summary="Region map",
    description="Locations and exits of a region (default: the player's) (FP-066).",
    responses=responses(404),
)
def region_map(service: Service, campaign_id: CampaignId, region_id: Id | None = None) -> RegionMap:
    return service.region_map(campaign_id, region_id)


@router.get(
    "/{campaign_id}/world-news",
    summary="News of the living world",
    description="NF-14, FP-028: what the player knows — comings and goings seen, while-away "
    "reports and the offscreen events they tell of (newest first), the last known whereabouts "
    "of characters, and the names the items refer to.",
    responses=responses(404),
)
def get_world_news(
    service: Service, campaign_id: CampaignId, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> WorldNews:
    return world_news(service.state(campaign_id), limit)


@router.get(
    "/{campaign_id}/relationships",
    summary="Relationship graph",
    description="FP-145: relationships in prose between the characters the player may see; "
    "hidden characters stay out.",
    responses=responses(404),
)
def get_relationships(service: Service, campaign_id: CampaignId) -> RelationshipGraph:
    return relationship_graph(service.state(campaign_id))


@router.get("/{campaign_id}/map/world", summary="World map", responses=responses(404))
def world_map(service: Service, campaign_id: CampaignId) -> WorldMap:
    return service.world_map(campaign_id)


class OfferAnswer(BaseModel):
    accept: bool


class PauseRequest(BaseModel):
    paused: bool


@router.get(
    "/{campaign_id}/quest-offers",
    summary="Quest offers",
    description="Offered quests wait for the player's answer (FP-090); stored with the game.",
    responses=responses(404),
)
def get_quest_offers(service: Service, campaign_id: CampaignId) -> list[Quest]:
    return service.quest_offers(campaign_id)


@router.post(
    "/{campaign_id}/quest-offers/{quest_id}",
    summary="Accept or decline a quest offer",
    responses=responses(404, 409, 422),
)
async def answer_quest_offer(
    service: Service, campaign_id: CampaignId, quest_id: EntityId, answer: OfferAnswer
) -> list[Quest]:
    return await service.answer_offer(campaign_id, quest_id, answer.accept)


@router.post(
    "/{campaign_id}/quests/{quest_id}/objectives/{objective_id}/complete",
    summary="Complete an objective",
    description="Completing the last required objective gives the rewards, exactly once.",
    responses=responses(404, 409, 422),
)
async def complete_objective(
    service: Service, campaign_id: CampaignId, quest_id: EntityId, objective_id: EntityId
) -> Quest:
    return await service.complete_objective(campaign_id, quest_id, objective_id)


@router.put(
    "/{campaign_id}/quests/{quest_id}/paused",
    summary="Pause or resume a quest",
    responses=responses(404, 409, 422),
)
async def pause_quest(
    service: Service, campaign_id: CampaignId, quest_id: EntityId, request: PauseRequest
) -> Quest:
    return await service.pause_quest(campaign_id, quest_id, request.paused)


@router.delete(
    "/{campaign_id}/quests/{quest_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Abandon a quest",
    responses=responses(404, 409, 422),
)
async def abandon_quest(service: Service, campaign_id: CampaignId, quest_id: EntityId) -> None:
    await service.abandon_quest(campaign_id, quest_id)


@router.get("/{campaign_id}/trackers", summary="Trackers", responses=responses(404))
def get_trackers(service: Service, campaign_id: CampaignId) -> list[Tracker]:
    return service.trackers(campaign_id)


@router.post(
    "/{campaign_id}/trackers",
    summary="Add, update or remove a tracker",
    description="The same validated change the AI proposes (FP-053): typed values per kind, "
    "countdowns store their deadline.",
    responses=responses(404, 409, 422),
)
async def change_tracker(
    service: Service, campaign_id: CampaignId, change: TrackerChange
) -> list[Tracker]:
    return await service.change_tracker(campaign_id, change)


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
    "travel time. An invalid exit changes nothing (422). With `progress_id` the generation can "
    "be followed (TI-14). Closing the request cancels the generation; nothing changes then.",
    responses=responses(404, 409, 422, 429, 502, 503),
)
async def move(
    service: Service,
    progress: Hub,
    http: Request,
    campaign_id: CampaignId,
    request: MoveRequest,
    progress_id: ProgressId = None,
) -> SceneView:
    with progress.track(progress_id):
        return await unless_disconnected(
            http, service.move(campaign_id, request.exit_id, request.companion_ids)
        )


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
