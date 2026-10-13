"""Campaign use cases (FP-100, FP-101, NF-06, FP-047, FP-027, FP-063, FP-064, NF-12).

Every mutation takes the campaign lock, loads, changes a copy through domain commands and
saves with the optimistic version check. A failed step saves nothing.
"""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from app.ai.gateway import AIGateway, AIUnavailable
from app.ai.proposals import apply_all, exit_between, history_command
from app.application.generation_service import GenerationService
from app.application.world_profiles import get_profile
from app.core.errors import AppError, ErrorCode
from app.domain.characters.actor import Actor
from app.domain.characters.spec import CharacterSpec
from app.domain.commands import (
    AddExit,
    AdvanceTime,
    Command,
    Equip,
    MoveActor,
    RemoveExit,
    Unequip,
    VisitLocation,
)
from app.domain.errors import RuleViolation
from app.domain.fields import Language, Name
from app.domain.ids import Id, new_id
from app.domain.items.thing import Thing
from app.domain.new_game import skeleton
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.quests import Quest
from app.domain.world.clock import Clock, clock
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.region import Region
from app.domain.world.time import GameTime
from app.persistence.repository import (
    Campaign,
    CampaignRepository,
    SettingsRepository,
    SnapshotInfo,
)

log = logging.getLogger(__name__)


class NewCampaign(BaseModel):
    name: Name
    world_profile_id: Id
    language: Language | None = Field(
        None, description="Narration language (BCP-47); default: the world profile's."
    )
    character: CharacterSpec | None = Field(
        None, description="Default: the world profile's character template."
    )
    seed: int | None = Field(None, ge=0, lt=2**63, description="RNG seed; default: random.")


class NewCampaignResult(BaseModel):
    campaign: Campaign
    intro: str


class ExitView(BaseModel):
    id: Id
    name: str
    travel_minutes: int
    to_location_id: Id
    to_region_id: Id
    explored: bool


class ThingStack(BaseModel):
    thing: Thing
    count: int


class SceneView(BaseModel):
    time: GameTime
    clock: Clock = Field(description="Segment, calendar date (indices) and lighting text.")
    location: Location
    region: Region | None
    player: Actor
    present: list[Actor]
    things: list[ThingStack]
    exits: list[ExitView]


class NewExitRequest(BaseModel):
    from_location_id: Id
    to_location_id: Id
    name: Name | None = Field(None, description="Default: the destination's name.")
    travel_minutes: int = Field(ge=0, le=7 * 1440)
    bidirectional: bool = True


class EquipRequest(BaseModel):
    item_id: Id
    slot: Id | None = Field(None, description="Gear slot id; default: first free of its type.")


class RegionView(BaseModel):
    region: Region
    locations: list[Location]


def busy() -> AppError:
    return AppError(
        ErrorCode.CONFLICT, 409, "Campaign is busy", "another turn or move is still running"
    )


def invalid(exc: RuleViolation) -> AppError:
    return AppError(ErrorCode.INVALID_ACTION, 422, "Invalid action", f"{exc.code}: {exc}")


def scene(state: GameState) -> SceneView:
    player = state.actors[state.player_id]
    if player.location_id is None:
        raise AppError(ErrorCode.CONFLICT, 409, "No scene", "the player has no location")
    location = state.locations[player.location_id]
    return SceneView(
        time=state.time,
        clock=clock(state.calendar, state.time),
        location=location,
        region=state.regions.get(location.region_id),
        player=player,
        present=[
            a
            for a in state.actors.values()
            if a.location_id == location.id and a.id != player.id and not a.hidden_from_player
        ],
        things=[ThingStack(thing=state.things[i], count=n) for i, n in location.things.items()],
        exits=[
            ExitView(
                id=e.id,
                name=e.name,
                travel_minutes=e.travel_minutes,
                to_location_id=e.to_location_id,
                to_region_id=state.locations[e.to_location_id].region_id,
                explored=not state.locations[e.to_location_id].is_stub,
            )
            for e in state.exits.values()
            if e.from_location_id == location.id
        ],
    )


def _not_found(what: str) -> AppError:
    return AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"{what} does not exist")


class CampaignService:
    def __init__(
        self,
        repo: CampaignRepository,
        profiles: SettingsRepository,
        gateway: Callable[[], AIGateway | None],
        *,
        rules: CampaignRules | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        seed: Callable[[], int] = lambda: secrets.randbits(63),
        generation_timeout: float | None = None,
    ) -> None:
        self.repo, self.profiles, self._gateway = repo, profiles, gateway
        self.rules = rules or CampaignRules()
        self.now, self.seed = now, seed
        self.generation_timeout = generation_timeout
        # ponytail: in-process locks, one backend process assumed (architecture §8.2);
        # a file lock or SQL when there are several workers.
        self.locks: dict[str, asyncio.Lock] = {}

    def gateway(self) -> AIGateway:
        gateway = self._gateway()
        if gateway is None:
            raise AIUnavailable("no valid AI provider configured")
        return gateway

    def generation(self) -> GenerationService:
        return GenerationService(self.gateway(), self.rules, self.generation_timeout)

    @asynccontextmanager
    async def exclusive(self, campaign_id: str) -> AsyncIterator[None]:
        """The campaign lock; a second writer gets 409 instead of waiting."""
        lock = self.locks.setdefault(campaign_id, asyncio.Lock())
        if lock.locked():
            raise busy()
        async with lock:
            yield

    def apply(self, state: GameState, commands: list[Command]) -> GameState:
        try:
            return apply_all(state, commands, self.rules)
        except RuleViolation as exc:
            raise invalid(exc) from exc

    # --- campaigns (FP-100, NF-06) ---------------------------------------------------

    def list_campaigns(self) -> list[Campaign]:
        return self.repo.list_campaigns()

    def get(self, campaign_id: str) -> Campaign:
        return self.repo.load(campaign_id)[0]

    def state(self, campaign_id: str) -> GameState:
        return self.repo.load(campaign_id)[1]

    async def create(self, request: NewCampaign) -> NewCampaignResult:
        """New game (FP-047): validated character, generated start, intro (FP-027). Nothing is
        stored unless every step succeeded."""
        start = get_profile(self.profiles, request.world_profile_id)
        try:
            state = skeleton(
                start,
                request.character,
                language=request.language,
                seed=self.seed() if request.seed is None else request.seed,
                rules=self.rules,
            )
        except RuleViolation as exc:
            raise invalid(exc) from exc
        generation = self.generation()
        state = await generation.new_world(state)
        entrance = next(
            r.entrance_location_id for r in state.regions.values() if r.entrance_location_id
        )
        state = self.apply(
            state,
            [
                MoveActor(actor_id=state.player_id, location_id=entrance),
                VisitLocation(location_id=entrance),
            ],
        )
        intro = await generation.intro(state)
        state = self.apply(
            state,
            [
                history_command(
                    state, role=Role.ASSISTANT, kind="intro", content=intro, created_at=self.now()
                )
            ],
        )
        taken = {c.id for c in self.repo.list_campaigns()}
        campaign = self.repo.create(new_id(request.name, taken, "campaign"), request.name, state)
        log.info("campaign_created", extra={"campaign_id": campaign.id})
        return NewCampaignResult(campaign=campaign, intro=intro)

    def rename(self, campaign_id: str, name: str) -> Campaign:
        return self.repo.rename(campaign_id, name)

    async def delete(self, campaign_id: str) -> None:
        async with self.exclusive(campaign_id):
            self.repo.delete(campaign_id)

    # --- snapshots (FP-101) ----------------------------------------------------------

    def snapshots(self, campaign_id: str) -> list[SnapshotInfo]:
        return self.repo.list_snapshots(campaign_id)

    async def snapshot(self, campaign_id: str) -> SnapshotInfo:
        async with self.exclusive(campaign_id):
            return self.repo.snapshot(campaign_id, "manual")

    async def restore(self, campaign_id: str, snapshot_id: str) -> Campaign:
        async with self.exclusive(campaign_id):
            return self.repo.restore(campaign_id, snapshot_id)

    # --- world (FP-063, FP-064, FP-062) ----------------------------------------------

    def scene(self, campaign_id: str) -> SceneView:
        return scene(self.state(campaign_id))

    def location(self, campaign_id: str, location_id: str) -> Location:
        state = self.state(campaign_id)
        if location_id not in state.locations:
            raise _not_found(f"location {location_id!r}")
        return state.locations[location_id]

    def region(self, campaign_id: str, region_id: str) -> RegionView:
        state = self.state(campaign_id)
        if region_id not in state.regions:
            raise _not_found(f"region {region_id!r}")
        members = [loc for loc in state.locations.values() if loc.region_id == region_id]
        return RegionView(region=state.regions[region_id], locations=members)

    def quests(self, campaign_id: str) -> list[Quest]:
        return list(self.state(campaign_id).quests.values())

    def history(self, campaign_id: str, limit: int) -> list[HistoryEntry]:
        return self.state(campaign_id).history[-limit:]

    async def equip(self, campaign_id: str, request: EquipRequest, *, wear: bool) -> Actor:
        """Equip or unequip a player's item (FP-043); health keeps its ratio."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            command: Command = (
                Equip(actor_id=state.player_id, item_id=request.item_id, slot=request.slot)
                if wear
                else Unequip(actor_id=state.player_id, item_id=request.item_id)
            )
            state = self.apply(state, [command])
            self.repo.save(campaign_id, state, campaign.version)
            return state.actors[state.player_id]

    async def add_exit(self, campaign_id: str, request: NewExitRequest) -> list[Exit]:
        """Manual exit (FP-063); a two-way exit gets its reverse edge unless it leads to an
        unexplored stub (that edge is added when the stub is expanded)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            origin = state.locations.get(request.from_location_id)
            target = state.locations.get(request.to_location_id)
            if origin is None or target is None or origin.id == target.id:
                raise invalid(RuleViolation("unknown_reference", "two different locations needed"))
            forward = exit_between(
                state, origin.id, target.id, request.name or target.name, request.travel_minutes
            ).model_copy(update={"bidirectional": request.bidirectional})
            commands: list[Command] = [AddExit(exit=forward)]
            if request.bidirectional and not target.is_stub:
                taken = {*state.exits, forward.id}
                back = forward.model_copy(
                    update={
                        "id": new_id(f"{target.id}-to-{origin.id}", taken, "exit"),
                        "from_location_id": target.id,
                        "to_location_id": origin.id,
                        "name": origin.name,
                    }
                )
                commands.append(AddExit(exit=back))
            state = self.apply(state, commands)
            self.repo.save(campaign_id, state, campaign.version)
            return [c.exit for c in commands if isinstance(c, AddExit)]

    async def remove_exit(self, campaign_id: str, exit_id: str) -> None:
        """Removes the exit and, for a two-way exit, its reverse edge (pairs stay consistent)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            exit = state.exits.get(exit_id)
            if exit is None:
                raise _not_found(f"exit {exit_id!r}")
            ids = [exit_id]
            if exit.bidirectional:
                ids += [
                    e.id
                    for e in state.exits.values()
                    if (e.from_location_id, e.to_location_id)
                    == (exit.to_location_id, exit.from_location_id)
                ]
            state = self.apply(state, [RemoveExit(exit_id=i) for i in ids])
            self.repo.save(campaign_id, state, campaign.version)

    async def move(
        self, campaign_id: str, exit_id: str, companion_ids: Sequence[str] = ()
    ) -> SceneView:
        """Travel through an exit of the current location (FP-064): a stub destination is
        expanded first (FP-062), party members come along, time advances by the travel time.
        `companion_ids` are other characters here who come along without joining the party
        (REG-3). Anything invalid changes nothing (422)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            player = state.actors[state.player_id]
            exit = state.exits.get(exit_id)
            if exit is None or exit.from_location_id != player.location_id:
                raise invalid(
                    RuleViolation("no_such_exit", f"{exit_id!r} is not an exit from here")
                )
            if player.is_dead:
                raise invalid(RuleViolation("actor_dead", "the player is dead"))
            for cid in companion_ids:
                c = state.actors.get(cid)
                if c is None or not c.is_npc or c.is_dead or c.location_id != player.location_id:
                    raise invalid(RuleViolation("invalid_companion", f"{cid!r} cannot come along"))
            target = exit.to_location_id
            state = await self.generation().expand(state, target)
            party = [
                m
                for m in player.party_member_ids
                if state.actors[m].location_id == player.location_id
            ]
            commands: list[Command] = [MoveActor(actor_id=player.id, location_id=target)]
            followers = list(dict.fromkeys([*party, *companion_ids]))
            commands += [MoveActor(actor_id=m, location_id=target) for m in followers]
            commands += [
                AdvanceTime(minutes=exit.travel_minutes),
                VisitLocation(location_id=target),
            ]
            state = self.apply(state, commands)
            entry = history_command(
                state, role=Role.SYSTEM, kind="move", created_at=self.now(), location_id=target
            )
            state = self.apply(state, [entry])
            self.repo.save(campaign_id, state, campaign.version)
            return scene(state)
