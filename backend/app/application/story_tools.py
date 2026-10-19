"""Lorebooks, story tools, plot notes and world editing (FP-075, FP-094, FP-024, FP-161,
FP-074). Source: `/api/lorebooks*`, `/api/story-tools/*`, `PUT /api/locations/:id`,
`/relocate`.

Mysteries and plot notes are private narrator knowledge, so reading them needs the game master
mode like editing locations and regions (403 otherwise). Lorebooks belong to the campaign.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.application.campaign_service import (
    CampaignService,
    _not_found,
    invalid,
    require_game_master,
)
from app.domain.commands import (
    Command,
    RemoveLocation,
    RemoveLorebook,
    SetLorebook,
    UpdateLocation,
    UpdateRegion,
)
from app.domain.errors import RuleViolation
from app.domain.fields import Level, Name, Text
from app.domain.ids import Id, new_id
from app.domain.naming import normalize
from app.domain.state import GameState
from app.domain.story.history import SceneSummary
from app.domain.story.lorebooks import Lorebook, from_sillytavern
from app.domain.story.mysteries import MysteryBox, MysteryThread
from app.domain.story.plot import PlotNotes
from app.domain.world.location import GenerationHints, Location, VehicleInfo
from app.domain.world.region import Region
from app.domain.world.scheduled_events import ScheduledEvent


class LorebookImport(BaseModel):
    name: Name
    data: dict[str, Any] = Field(description="A SillyTavern world info export (`entries`).")
    enabled: bool = True


class LorebookSummary(BaseModel):
    id: Id
    name: str
    enabled: bool
    entries: int
    tokens: int = Field(description="About 4 characters per token, like legacy.")


class MysteryView(BaseModel):
    threads: list[MysteryThread]
    boxes: list[MysteryBox]


class Page[T](BaseModel):
    items: list[T]
    total: int
    offset: int
    limit: int


class LocationPatch(BaseModel):
    """Only the fields sent are changed; `region_id` moves the place to another region."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    description: Text | None = None
    short_description: Text | None = None
    region_id: Id | None = None
    base_level: Level | None = None
    danger_level: int | None = Field(None, ge=1, le=5)
    controlling_faction_id: Id | None = None
    generation_hints: GenerationHints | None = None
    vehicle: VehicleInfo | None = None


class RegionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    description: Text | None = None
    short_description: Text | None = None
    parent_region_id: Id | None = None
    entrance_location_id: Id | None = None
    controlling_faction_id: Id | None = None
    average_level: Level | None = None
    danger_modifier: int | None = Field(None, ge=-4, le=4)


def _page[T](items: list[T], offset: int, limit: int) -> Page[T]:
    return Page(items=items[offset : offset + limit], total=len(items), offset=offset, limit=limit)


def _matches(query: str | None, *texts: str) -> bool:
    return not query or any(normalize(query) in normalize(t) for t in texts)


def summary(book: Lorebook) -> LorebookSummary:
    return LorebookSummary(
        id=book.id,
        name=book.name,
        enabled=book.enabled,
        entries=len(book.entries),
        tokens=sum(len(e.content) for e in book.entries) // 4,
    )


class StoryTools:
    def __init__(self, campaigns: CampaignService) -> None:
        self.campaigns = campaigns

    def _gm_state(self, campaign_id: str) -> GameState:
        state = self.campaigns.state(campaign_id)
        require_game_master(self.campaigns.rules_of(state))
        return state

    # --- lorebooks (FP-075) -------------------------------------------------------------

    def lorebooks(self, campaign_id: str) -> list[LorebookSummary]:
        books = self.campaigns.state(campaign_id).lorebooks.values()
        return [summary(b) for b in sorted(books, key=lambda b: b.name)]

    def lorebook(self, campaign_id: str, book_id: str) -> Lorebook:
        found = self.campaigns.state(campaign_id).lorebooks.get(book_id)
        if found is None:
            raise _not_found(f"lorebook {book_id!r}")
        return found

    async def import_lorebook(self, campaign_id: str, request: LorebookImport) -> LorebookSummary:
        """SillyTavern JSON in, a new lorebook of this campaign out (422 for another shape)."""
        made: list[Lorebook] = []

        def commands(state: GameState) -> list[Command]:
            try:
                book = from_sillytavern(
                    new_id(request.name, state.lorebooks, "lorebook"), request.name, request.data
                )
            except (ValueError, ValidationError) as exc:
                raise invalid(RuleViolation("invalid_lorebook", str(exc)[:300])) from exc
            made.append(book.model_copy(update={"enabled": request.enabled}))
            return [SetLorebook(lorebook=made[0])]

        await self.campaigns._change(campaign_id, commands)
        return summary(made[0])

    async def enable_lorebook(
        self, campaign_id: str, book_id: str, enabled: bool
    ) -> LorebookSummary:
        def commands(state: GameState) -> list[Command]:
            book = state.lorebooks.get(book_id)
            if book is None:
                raise _not_found(f"lorebook {book_id!r}")
            return [SetLorebook(lorebook=book.model_copy(update={"enabled": enabled}))]

        state = await self.campaigns._change(campaign_id, commands)
        return summary(state.lorebooks[book_id])

    async def remove_lorebook(self, campaign_id: str, book_id: str) -> None:
        """The campaign's earlier snapshots keep it (nothing is lost for good)."""
        await self.campaigns._change(campaign_id, lambda _: [RemoveLorebook(lorebook_id=book_id)])

    # --- story tools (FP-094, FP-024) ---------------------------------------------------

    def mysteries(self, campaign_id: str, query: str | None) -> MysteryView:
        state = self._gm_state(campaign_id)
        boxes = [
            b for b in state.mystery_boxes.values() if _matches(query, b.name, b.text, *b.keys)
        ]
        threads = [
            t
            for t in state.mystery_threads.values()
            if _matches(query, t.name, t.summary, *t.keys) or set(t.box_ids) & {b.id for b in boxes}
        ]
        return MysteryView(threads=threads, boxes=boxes)

    def scenes(
        self, campaign_id: str, query: str | None, offset: int, limit: int
    ) -> Page[SceneSummary]:
        scenes = self.campaigns.state(campaign_id).scenes
        found = [s for s in scenes if _matches(query, s.summary, *s.details)]
        return _page(found, offset, limit)

    def scheduled(
        self, campaign_id: str, query: str | None, offset: int, limit: int
    ) -> Page[ScheduledEvent]:
        events = self.campaigns.scheduled_events(campaign_id)
        return _page([e for e in events if _matches(query, e.event)], offset, limit)

    def plot(self, campaign_id: str) -> PlotNotes:
        return self._gm_state(campaign_id).plot

    # --- world editing (FP-074) ---------------------------------------------------------

    async def edit_location(
        self, campaign_id: str, location_id: str, patch: LocationPatch
    ) -> Location:
        def commands(state: GameState) -> list[Command]:
            require_game_master(self.campaigns.rules_of(state))
            loc = state.locations.get(location_id)
            if loc is None:
                raise _not_found(f"location {location_id!r}")
            changes = patch.model_dump(exclude_unset=True)
            edited = Location.model_validate(loc.model_dump() | changes)
            out: list[Command] = [UpdateLocation(location=edited)]
            old = state.regions.get(loc.region_id)
            if old and edited.region_id != loc.region_id and old.entrance_location_id == loc.id:
                # it no longer belongs there: the old region keeps no foreign entrance
                out.append(
                    UpdateRegion(region=old.model_copy(update={"entrance_location_id": None}))
                )
            return out

        state = await self.campaigns._change(campaign_id, commands)
        return state.locations[location_id]

    async def delete_location(self, campaign_id: str, location_id: str) -> None:
        """FP-074: not where the player is, nor with anyone there; a pending region whose way
        in starts here must go first (its entrance would hang in the air)."""

        def commands(state: GameState) -> list[Command]:
            require_game_master(self.campaigns.rules_of(state))
            if location_id not in state.locations:
                raise _not_found(f"location {location_id!r}")
            for stub in state.region_stubs.values():
                if stub.exit_location_id == location_id and stub.entrance_stub_id != location_id:
                    entrance = state.locations[stub.entrance_stub_id].name
                    raise invalid(
                        RuleViolation("location_in_use", f"the way into {entrance} starts here")
                    )
            return [RemoveLocation(location_id=location_id)]

        await self.campaigns._change(campaign_id, commands)

    async def edit_region(self, campaign_id: str, region_id: str, patch: RegionPatch) -> Region:
        def commands(state: GameState) -> list[Command]:
            require_game_master(self.campaigns.rules_of(state))
            region = state.regions.get(region_id)
            if region is None:
                raise _not_found(f"region {region_id!r}")
            edited = Region.model_validate(
                region.model_dump() | patch.model_dump(exclude_unset=True)
            )
            entrance = state.locations.get(edited.entrance_location_id or "")
            if entrance is not None and entrance.region_id != region_id:
                raise invalid(
                    RuleViolation("not_in_region", f"{entrance.id!r} is not in {region_id!r}")
                )
            return [UpdateRegion(region=edited)]

        state = await self.campaigns._change(campaign_id, commands)
        return state.regions[region_id]
