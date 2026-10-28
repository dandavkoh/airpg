"""Campaign use cases (FP-100, FP-101, NF-06, FP-047, FP-027, FP-063, FP-064, NF-12).

Every mutation takes the campaign lock, loads, changes a copy through domain commands and
saves with the optimistic version check. A failed step saves nothing.
"""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIError, AIGateway, AIUnavailable, Message, StructuredRequest
from app.ai.proposals import (
    apply_all,
    arrival_commands,
    exit_between,
    history_command,
    new_place_commands,
    to_commands,
)
from app.ai.schemas.changes import ObjectiveCompleted, TrackerChange
from app.ai.schemas.generation import AbilityOptions, HostileArrival
from app.ai.schemas.intent import ActionSuggestions
from app.ai.schemas.world_profile import ProfileSection
from app.application.barter_service import Barter, SessionView, TradeResult
from app.application.barter_service import view as barter_view
from app.application.character_sheet import (
    CharacterSheet,
    NeedLine,
    SpellLine,
    character_sheet,
    need_lines,
    spell_lines,
)
from app.application.crafting_service import (
    Conversion,
    CraftOutcome,
    CraftRequest,
    Items,
    OpenResult,
    convert_to_currency,
    currency_conversion,
    install_module,
    remove_module,
    set_implant,
)
from app.application.generation_service import GenerationService
from app.application.memories import Memories
from app.application.world_events import WorldEvents
from app.application.world_profiles import get_profile
from app.core.errors import AppError, ErrorCode
from app.domain.characters import abilities
from app.domain.characters.actor import (
    Ability,
    Actor,
    PointPools,
    max_health,
    point_pools,
)
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spec import CharacterSpec
from app.domain.characters.spells import Spell, SpellText
from app.domain.characters.status_effects import StatusEffect, StatusText
from app.domain.commands import (
    AddAbility,
    AddActor,
    AddExit,
    AddFaction,
    AddStatusEffect,
    AdvanceTime,
    AnswerQuestOffer,
    ChangeStanding,
    CheckHidden,
    ChooseAbilities,
    Command,
    EditAbility,
    EditSpell,
    EditStatusEffect,
    Equip,
    ForgetAbilities,
    ForgetAbility,
    ForgetSpells,
    Holder,
    IncreaseAttribute,
    IncreaseSkill,
    LearnSpell,
    MoveActor,
    RemoveExit,
    RemoveFaction,
    RemoveQuest,
    RemoveSpell,
    RemoveStatusEffect,
    ResetAttributes,
    ResetSkills,
    SetAbilityOptions,
    SetCalendar,
    SetFavorite,
    SetGuidance,
    SetPartyMember,
    SetQuestPaused,
    SwapSpell,
    Unequip,
    UpdateFaction,
    VisitLocation,
)
from app.domain.encounter import Combat
from app.domain.errors import RuleViolation
from app.domain.fields import Label, Language, Name, Text
from app.domain.ids import Id, new_id
from app.domain.items.barter import Line
from app.domain.items.load import Load, load, travel_minutes
from app.domain.items.thing import Thing
from app.domain.modifiers import external_modifiers
from app.domain.new_game import skeleton
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.factions import Faction, reached_tier
from app.domain.story.history import HistoryEntry, Role
from app.domain.story.quests import Quest
from app.domain.story.trackers import Tracker, TrackerLine, tracker_lines
from app.domain.world.calendar import Calendar
from app.domain.world.clock import Clock, clock
from app.domain.world.danger import plan_arrival
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.maps import RegionMap, WorldMap, region_map, world_map
from app.domain.world.profile import WorldProfile
from app.domain.world.region import Region
from app.domain.world.routes import Route, fast_travel_route
from app.domain.world.scheduled_events import ScheduledEvent
from app.domain.world.time import GameTime
from app.domain.world.vehicles import aboard
from app.domain.world.weather import LocalWeather, local_weather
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
    image_id: Id | None = None


class ThingStack(BaseModel):
    thing: Thing
    count: int


class RegionRef(BaseModel):
    id: Id
    name: str


class SceneView(BaseModel):
    time: GameTime
    clock: Clock = Field(description="Segment, calendar date (indices) and lighting text.")
    weather: LocalWeather = Field(description="Exposure and the current regional weather.")
    location: Location
    region: Region | None
    player: Actor
    present: list[Actor]
    things: list[ThingStack]
    exits: list[ExitView]
    aboard: Location | None = Field(
        None, description="The vehicle the player is in, also from any room of a huge one."
    )
    language: Language = Field(description="Narration language of the campaign (BCP-47).")
    ui_theme: Id | None = Field(description="Display theme of the world profile (NF-15).")
    module_label: Label | None = Field(
        None, description="The world's own name for modules; null: the UI's own word."
    )
    implant_label: Label | None = Field(
        None, description="The world's own name for implants; null: the UI's own word."
    )
    in_combat: bool = Field(description="FP-097: a fight is going on.")
    combat: Combat | None = Field(
        None, description="§14.1: initiative order and round, without hidden characters."
    )
    max_health: dict[Id, int] = Field(
        description="FP-095: maximum health of the player and of every present character, "
        "for health bars; derived on the server."
    )
    needs: list[NeedLine] = Field(
        default=[], description="FP-039: the player's need bars with the threshold reached."
    )
    load: Load = Field(description="What the player carries against the carrying capacity (kg).")
    spells: list[SpellLine] = Field(
        default=[], description="FP-182: the player's spells with cost and whether mana covers it."
    )
    trackers: list[TrackerLine] = Field(
        default=[],
        description="FP-053: the trackers the player knows of, a countdown with its time left "
        "(quest time limits).",
    )
    region_path: list[RegionRef] = Field(
        default=[],
        description="FP-061: the regions around the current one, outermost first "
        "(e.g. the village around the inn).",
    )


class NewPlace(BaseModel):
    """A destination that does not exist yet; generated when first entered (FP-062)."""

    name: Name
    description: Text = ""
    kind: Literal["location", "region"] = Field(
        "location",
        description="`location`: a new place in the same region (a room, a square); `region`: "
        "a new region within the current one, entered through its entrance (an inn).",
    )


class NewExitRequest(BaseModel):
    from_location_id: Id
    to_location_id: Id | None = Field(None, description="An existing location, or …")
    new_place: NewPlace | None = Field(None, description="… a new one (exactly one of both).")
    name: Name | None = Field(None, description="Default: the destination's name.")
    travel_minutes: int = Field(ge=0, le=7 * 1440)

    @model_validator(mode="after")
    def _one_destination(self) -> Self:
        if (self.to_location_id is None) == (self.new_place is None):
            raise ValueError("give either to_location_id or new_place")
        return self


class EquipRequest(BaseModel):
    item_id: Id
    slot: Id | None = Field(None, description="Gear slot id; default: first free of its type.")


class ThingView(BaseModel):
    thing: Thing
    contents: list[ThingStack] = Field(description="A container's opened contents.")


class Standing(BaseModel):
    faction_id: Id
    value: int
    tier: str = Field(description="Label of the reputation tier reached; empty below all.")


class CalendarView(BaseModel):
    calendar: Calendar
    clock: Clock


class RegionView(BaseModel):
    region: Region
    locations: list[Location]


def busy() -> AppError:
    return AppError(
        ErrorCode.CONFLICT, 409, "Campaign is busy", "another turn or move is still running"
    )


def invalid(exc: RuleViolation, loc: tuple[str, ...] = ("body",)) -> AppError:
    """`loc` is where `exc.field` sits in the request, for the 422 field errors."""
    errors: list[dict[str, object]] | None = None
    if exc.field:
        errors = [{"loc": [*loc, *exc.field], "msg": str(exc), "type": exc.code}]
    detail = f"{exc.code}: {exc}"
    return AppError(ErrorCode.INVALID_ACTION, 422, "Invalid action", detail, errors)


def region_path(state: GameState, region_id: str) -> list[RegionRef]:
    """The parents of a region, outermost first; the invariants rule out cycles."""
    path: list[RegionRef] = []
    parent = state.regions[region_id].parent_region_id if region_id in state.regions else None
    while parent is not None and parent in state.regions:
        region = state.regions[parent]
        path.insert(0, RegionRef(id=region.id, name=region.name))
        parent = region.parent_region_id
    return path


def _own_label(world: WorldProfile, field: str) -> str | None:
    """A label the profile changed from its default, in the campaign language."""
    value = getattr(world, field)
    return None if value == WorldProfile.model_fields[field].default else value


def _visible_combat(state: GameState) -> Combat | None:
    if state.combat is None:
        return None
    seen = [c for c in state.combat.order if not state.actors[c.actor_id].hidden_from_player]
    return state.combat.model_copy(update={"order": seen})


def scene(state: GameState, rules: CampaignRules) -> SceneView:
    player = state.actors[state.player_id]
    if player.location_id is None:
        raise AppError(ErrorCode.CONFLICT, 409, "No scene", "the player has no location")
    location = state.locations[player.location_id]
    present = [
        a
        for a in state.actors.values()
        if a.location_id == location.id and a.id != player.id and not a.hidden_from_player
    ]
    return SceneView(
        time=state.time,
        clock=clock(state.calendar, state.time),
        weather=local_weather(state.regions, location),
        location=location,
        region=state.regions.get(location.region_id),
        aboard=state.locations.get(aboard(state, location.id) or ""),
        language=state.language,
        ui_theme=state.world.ui_theme,
        module_label=_own_label(state.world, "module_label"),
        implant_label=_own_label(state.world, "implant_label"),
        player=player,
        present=present,
        in_combat=state.in_combat,
        combat=_visible_combat(state),
        max_health={
            a.id: max_health(a, rules.character, external_modifiers(state, a))
            for a in [player, *present]
        },
        things=[ThingStack(thing=state.things[i], count=n) for i, n in location.things.items()],
        needs=need_lines(player),
        load=load(state, player, rules.character),
        spells=spell_lines(player, rules),
        region_path=region_path(state, location.region_id),
        trackers=tracker_lines(
            (t for t in state.trackers.values() if not t.hidden_from_player), state.time
        ),
        exits=[
            ExitView(
                id=e.id,
                name=e.name,
                travel_minutes=e.travel_minutes,
                to_location_id=e.to_location_id,
                to_region_id=state.locations[e.to_location_id].region_id,
                explored=not state.locations[e.to_location_id].is_stub,
                image_id=e.image_id,
            )
            for e in state.exits.values()
            if e.from_location_id == location.id
        ],
    )


def as_abilities(answer: AbilityOptions) -> list[Ability]:
    return [Ability(**a.model_dump()) for a in answer.abilities]


def player_selection(player: Actor, rules: CampaignRules) -> abilities.Selection | None:
    """FP-034: the player's pending ability selection under the campaign's limits."""
    return abilities.selection(
        player,
        rules.abilities_per_level,
        rules.ability_options_per_level,
        rules.max_abilities,
        rules.forget_to_learn,
        rules.ability_schedule,
    )


def pending_choice(state: GameState, rules: CampaignRules) -> None:
    """FP-020: an open ability selection, a spell waiting for one to forget or a quest offer
    blocks turns and moves (409)."""
    player = state.actors[state.player_id]
    if player_selection(player, rules):
        raise AppError(
            ErrorCode.PENDING_CHOICE, 409, "Choice pending", "ability_selection: choose abilities"
        )
    if player.pending_spells:
        raise AppError(
            ErrorCode.PENDING_CHOICE, 409, "Choice pending", "spell_swap: forget a spell or not"
        )
    if state.quest_offers:
        raise AppError(
            ErrorCode.PENDING_CHOICE, 409, "Choice pending", "quest_offer: answer the quest offers"
        )


def require_game_master(rules: CampaignRules) -> None:
    """The GM tools (FP-005, FP-007, FP-008, FP-010, FP-050, FP-074, FP-162): 403 without."""
    if not rules.game_master_mode:
        raise AppError(
            ErrorCode.GAME_MASTER_REQUIRED,
            403,
            "Game master mode required",
            "game_master_mode_required: switch on game_master_mode in the campaign rules",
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

    def rules_of(self, state: GameState) -> CampaignRules:
        """FP-105: the campaign's own rules, else the app defaults."""
        return state.rules or self.rules

    def generation(self, state: GameState | None = None) -> GenerationService:
        rules = self.rules_of(state) if state else self.rules
        return GenerationService(self.gateway(), rules, self.generation_timeout)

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
            return apply_all(state, commands, self.rules_of(state))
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
            raise invalid(exc, ("body", "character")) from exc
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

    async def delete_snapshot(self, campaign_id: str, snapshot_id: str) -> None:
        async with self.exclusive(campaign_id):
            self.repo.delete_snapshot(campaign_id, snapshot_id)

    # --- world (FP-063, FP-064, FP-062) ----------------------------------------------

    def scene(self, campaign_id: str) -> SceneView:
        state = self.state(campaign_id)
        return scene(state, self.rules_of(state))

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

    def calendar(self, campaign_id: str) -> CalendarView:
        state = self.state(campaign_id)
        return CalendarView(calendar=state.calendar, clock=clock(state.calendar, state.time))

    async def set_calendar(self, campaign_id: str, calendar: Calendar) -> CalendarView:
        """FP-070 (B8-02): game master only; incompatible calendars are 422."""

        def commands(state: GameState) -> list[Command]:
            require_game_master(self.rules_of(state))
            return [SetCalendar(calendar=calendar)]

        state = await self._change(campaign_id, commands)
        return CalendarView(calendar=state.calendar, clock=clock(state.calendar, state.time))

    async def generate_calendar(self, world: WorldProfile) -> Calendar:
        """A calendar that fits the world profile, by AI (FP-070)."""
        return await self.generation().calendar(world)

    async def generate_profile_section(
        self, world: WorldProfile, section: ProfileSection, instructions: str
    ) -> WorldProfile:
        """One section of a world profile, by AI after the user's wishes (FP-150)."""
        return await self.generation().profile_section(world, section, instructions)

    # --- party and factions (FP-041, FP-046, FP-092) ----------------------------------

    async def _change(
        self, campaign_id: str, commands: Callable[[GameState], list[Command]]
    ) -> GameState:
        """Load, apply, save under the lock; a broken rule changes nothing (422)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            state = self.apply(state, commands(state))
            self.repo.save(campaign_id, state, campaign.version)
            return state

    def party(self, campaign_id: str) -> list[Actor]:
        state = self.state(campaign_id)
        return [state.actors[m] for m in state.actors[state.player_id].party_member_ids]

    async def set_party_member(self, campaign_id: str, actor_id: str, member: bool) -> list[Actor]:
        state = await self._change(
            campaign_id, lambda _: [SetPartyMember(actor_id=actor_id, member=member)]
        )
        return [state.actors[m] for m in state.actors[state.player_id].party_member_ids]

    def factions(self, campaign_id: str) -> list[Faction]:
        return list(self.state(campaign_id).factions.values())

    async def add_faction(self, campaign_id: str, faction: Faction) -> Faction:
        await self._change(campaign_id, lambda _: [AddFaction(faction=faction)])
        return faction

    async def update_faction(self, campaign_id: str, faction_id: str, faction: Faction) -> Faction:
        if faction.id != faction_id:
            raise AppError(ErrorCode.VALIDATION_ERROR, 422, "Validation failed", "id mismatch")
        await self._change(campaign_id, lambda _: [UpdateFaction(faction=faction)])
        return faction

    async def remove_faction(self, campaign_id: str, faction_id: str) -> None:
        """Only an unused faction can go: references make the state invalid (422)."""
        await self._change(campaign_id, lambda _: [RemoveFaction(faction_id=faction_id)])

    async def set_standing(self, campaign_id: str, faction_id: str, value: int) -> Actor:
        def commands(state: GameState) -> list[Command]:
            current = state.actors[state.player_id].faction_standings.get(faction_id, 0)
            return [ChangeStanding(faction_id=faction_id, delta=value - current)]

        state = await self._change(campaign_id, commands)
        return state.actors[state.player_id]

    # --- items (FP-081, FP-082, FP-083) ------------------------------------------------

    def items(self, state: GameState) -> Items:
        return Items(self.gateway, self.rules_of(state), self.now)

    async def _with_state[T](
        self, campaign_id: str, change: Callable[[GameState], Awaitable[tuple[GameState, T]]]
    ) -> T:
        """Load, change (domain rules raise 422), save under the lock."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            try:
                state, result = await change(state)
            except RuleViolation as exc:
                raise invalid(exc) from exc
            self.repo.save(campaign_id, state, campaign.version)
            return result

    async def craft(self, campaign_id: str, request: CraftRequest) -> CraftOutcome:
        return await self._with_state(campaign_id, lambda s: self.items(s).craft(s, request))

    async def open_container(self, campaign_id: str, thing_id: str, action: str) -> OpenResult:
        return await self._with_state(
            campaign_id, lambda s: self.items(s).open(s, thing_id, action)
        )

    async def _sync(self, campaign_id: str, change: Callable[[GameState], GameState]) -> SceneView:
        async def run(state: GameState) -> tuple[GameState, SceneView]:
            changed = change(state)
            return changed, scene(changed, self.rules_of(changed))

        return await self._with_state(campaign_id, run)

    async def move_thing(
        self, campaign_id: str, thing_id: str, target: Holder, count: int
    ) -> SceneView:
        return await self._sync(
            campaign_id, lambda s: self.items(s).move(s, thing_id, target, count)
        )

    async def split_stack(self, campaign_id: str, thing_id: str, count: int) -> SceneView:
        return await self._sync(campaign_id, lambda s: self.items(s).split(s, thing_id, count))

    async def merge_stacks(self, campaign_id: str, keep_id: str, merge_ids: list[str]) -> SceneView:
        return await self._sync(campaign_id, lambda s: self.items(s).merge(s, keep_id, merge_ids))

    async def install_module(
        self, campaign_id: str, base_id: str, module_id: str, slot_type: str | None
    ) -> SceneView:
        return await self._sync(
            campaign_id,
            lambda s: install_module(s, base_id, module_id, slot_type, self.rules_of(s)),
        )

    async def remove_module(self, campaign_id: str, base_id: str, module_id: str) -> SceneView:
        return await self._sync(
            campaign_id, lambda s: remove_module(s, base_id, module_id, self.rules_of(s))
        )

    async def set_implant(self, campaign_id: str, item_id: str, install: bool) -> Actor:
        view = await self._sync(
            campaign_id, lambda s: set_implant(s, item_id, install, self.rules_of(s))
        )
        return view.player

    def currency_conversion(self, campaign_id: str, thing_id: str) -> Conversion:
        """FP-086 preview: nothing changes."""
        try:
            return currency_conversion(self.state(campaign_id), thing_id)
        except RuleViolation as exc:
            raise invalid(exc) from exc

    async def convert_to_currency(
        self, campaign_id: str, thing_id: str, expected: Conversion
    ) -> Conversion:
        async def run(state: GameState) -> tuple[GameState, Conversion]:
            try:
                return convert_to_currency(state, thing_id, expected, self.rules_of(state))
            except RuleViolation as exc:
                if exc.code == "conversion_changed":  # legacy: review the warning again
                    raise AppError(ErrorCode.CONFLICT, 409, "Conflict", str(exc)) from exc
                raise

        return await self._with_state(campaign_id, run)

    def thing(self, campaign_id: str, thing_id: str) -> ThingView:
        state = self.state(campaign_id)
        found = state.things.get(thing_id)
        if found is None:
            raise _not_found(f"thing {thing_id!r}")
        return ThingView(
            thing=found,
            contents=[
                ThingStack(thing=state.things[i], count=n) for i, n in found.contents.items()
            ],
        )

    # --- barter (FP-084) -------------------------------------------------------------

    def barter(self, state: GameState) -> Barter:
        return Barter(self.gateway, self.rules_of(state), self.now)

    async def start_trade(self, campaign_id: str, npc_id: str) -> SessionView:
        return await self._with_state(campaign_id, lambda s: self.barter(s).start(s, npc_id))

    async def haggle(self, campaign_id: str, session_id: str, offer: str) -> SessionView:
        return await self._with_state(
            campaign_id, lambda s: self.barter(s).haggle(s, session_id, offer)
        )

    async def commit_trade(
        self,
        campaign_id: str,
        session_id: str,
        gives: list[Line],
        takes: list[Line],
        accept_shortfall: bool,
    ) -> TradeResult:
        async def run(state: GameState) -> tuple[GameState, TradeResult]:
            return self.barter(state).commit(
                state, session_id, gives, takes, accept_shortfall=accept_shortfall
            )

        return await self._with_state(campaign_id, run)

    async def conclude_trade(self, campaign_id: str, session_id: str) -> None:
        async def run(state: GameState) -> tuple[GameState, None]:
            return self.barter(state).conclude(state, session_id), None

        await self._with_state(campaign_id, run)

    def trade(self, campaign_id: str, session_id: str) -> SessionView:
        state = self.state(campaign_id)
        session = state.barter_sessions.get(session_id)
        if session is None:
            raise _not_found(f"barter session {session_id!r}")
        return barter_view(state, session)

    def scheduled_events(self, campaign_id: str) -> list[ScheduledEvent]:
        events = self.state(campaign_id).scheduled_events.values()
        return sorted(events, key=lambda e: (e.due.total_minutes, e.id))

    # --- abilities, skills, suggestions (FP-034, FP-033, FP-015) -----------------------

    def ability_selection(self, campaign_id: str) -> abilities.Selection | None:
        state = self.state(campaign_id)
        player, rules = state.actors[state.player_id], self.rules_of(state)
        return player_selection(player, rules)

    async def generate_ability_options(self, campaign_id: str) -> abilities.Selection:
        """One AI call for the pending level's missing options (legacy generated them while
        resolving the selection state); stored with the campaign until chosen."""

        async def run(state: GameState) -> tuple[GameState, abilities.Selection]:
            player, rules = state.actors[state.player_id], self.rules_of(state)
            pending = player_selection(player, rules)
            if pending is None:
                raise RuleViolation("nothing_pending", "no ability selection is pending")
            if not pending.options_ready:

                def check(answer: AbilityOptions) -> list[str]:
                    return abilities.option_problems(player, pending, as_abilities(answer))

                req = StructuredRequest(
                    purpose="abilities",
                    system=system_prompt(state.world, state.language),
                    messages=[
                        Message(
                            "user",
                            user_prompt(
                                "ability_options",
                                state,
                                player=player,
                                level=pending.level,
                                count=pending.options_to_generate,
                                required=pending.required,
                                excluded=abilities.excluded_names(player),
                            ),
                        )
                    ],
                    schema=AbilityOptions,
                    check=check,
                )
                answer = (await self.gateway().complete_structured(req)).value
                command = SetAbilityOptions(
                    actor_id=player.id, level=pending.level, options=as_abilities(answer)
                )
                state = apply_all(state, [command], rules)
            ready = player_selection(state.actors[state.player_id], rules)
            assert ready is not None
            return state, ready

        return await self._with_state(campaign_id, run)

    async def choose_abilities(
        self,
        campaign_id: str,
        level: int,
        selected: list[str],
        declined: list[str],
        forgotten: Sequence[str] = (),
    ) -> Actor:
        def commands(s: GameState) -> list[Command]:
            rules = self.rules_of(s)
            return [
                ChooseAbilities(
                    actor_id=s.player_id,
                    level=level,
                    selected=selected,
                    declined=declined,
                    forgotten=list(forgotten),
                    required=rules.abilities_per_level,
                    options_per_level=rules.ability_options_per_level,
                    limit=rules.max_abilities,
                    forget=rules.forget_to_learn,
                    schedule=rules.ability_schedule,
                )
            ]

        return self._player(await self._change(campaign_id, commands))

    async def add_ability(self, campaign_id: str, ability: Ability) -> Actor:
        """FP-034: an ability of the player's own, within the limit (422 `ability_limit`)."""
        state = await self._change(
            campaign_id, lambda s: [AddAbility(actor_id=s.player_id, ability=ability)]
        )
        return self._player(state)

    async def forget_ability(self, campaign_id: str, name: str) -> Actor:
        state = await self._change(
            campaign_id, lambda s: [ForgetAbility(actor_id=s.player_id, name=name)]
        )
        return self._player(state)

    async def add_spell(self, campaign_id: str, text: SpellText) -> Actor:
        """FP-182: a spell of the player's own, within the limit (422 `spell_limit`)."""

        def commands(s: GameState) -> list[Command]:
            caster = s.actors[s.player_id]
            taken = {x.id for x in [*caster.spells, *caster.pending_spells]}
            spell = Spell(id=new_id(text.name, taken, "spell"), **text.model_dump())
            return [LearnSpell(actor_id=s.player_id, spell=spell)]

        return self._player(await self._change(campaign_id, commands))

    async def remove_spell(self, campaign_id: str, spell_id: str) -> Actor:
        state = await self._change(
            campaign_id, lambda s: [RemoveSpell(actor_id=s.player_id, spell_id=spell_id)]
        )
        return self._player(state)

    async def swap_spell(self, campaign_id: str, forget_spell_id: str | None) -> Actor:
        """FP-182: the oldest waiting spell replaces `forget_spell_id`, or is let go (None)."""
        state = await self._change(
            campaign_id,
            lambda s: [SwapSpell(actor_id=s.player_id, forget_spell_id=forget_spell_id)],
        )
        return self._player(state)

    async def edit_ability(self, campaign_id: str, name: str, ability: Ability) -> Actor:
        """FP-034: the player rewrites one of their abilities; validated like any change."""
        state = await self._change(
            campaign_id, lambda s: [EditAbility(actor_id=s.player_id, name=name, ability=ability)]
        )
        return state.actors[state.player_id]

    async def edit_spell(self, campaign_id: str, spell_id: str, text: SpellText) -> Actor:
        """FP-182: the player rewrites one of their spells; validated like any change."""
        state = await self._change(
            campaign_id,
            lambda s: [EditSpell(actor_id=s.player_id, spell_id=spell_id, text=text)],
        )
        return state.actors[state.player_id]

    async def add_status_effect(self, campaign_id: str, text: StatusText) -> Actor:
        """The player gives their character a status effect of their own (text only)."""

        def commands(state: GameState) -> list[Command]:
            taken = {e.id for e in state.actors[state.player_id].status_effects}
            effect = StatusEffect(id=new_id(text.name, taken, "effect"), **text.model_dump())
            return [AddStatusEffect(actor_id=state.player_id, effect=effect)]

        return self._player(await self._change(campaign_id, commands))

    async def edit_status_effect(self, campaign_id: str, effect_id: str, text: StatusText) -> Actor:
        state = await self._change(
            campaign_id,
            lambda s: [EditStatusEffect(actor_id=s.player_id, effect_id=effect_id, text=text)],
        )
        return self._player(state)

    async def remove_status_effect(self, campaign_id: str, effect_id: str) -> Actor:
        state = await self._change(
            campaign_id, lambda s: [RemoveStatusEffect(actor_id=s.player_id, effect_id=effect_id)]
        )
        return self._player(state)

    async def reset_points(self, campaign_id: str) -> Actor:
        """FP-033: attributes and skills back to the baseline, every point free again."""
        state = await self._change(
            campaign_id,
            lambda s: [ResetAttributes(actor_id=s.player_id), ResetSkills(actor_id=s.player_id)],
        )
        return self._player(state)

    async def reset_abilities(self, campaign_id: str) -> Actor:
        """FP-034: all abilities forgotten; the selection opens again for every level."""
        state = await self._change(campaign_id, lambda s: [ForgetAbilities(actor_id=s.player_id)])
        return self._player(state)

    async def reset_spells(self, campaign_id: str) -> Actor:
        """FP-182: all spells forgotten; new ones are learned in the story."""
        state = await self._change(campaign_id, lambda s: [ForgetSpells(actor_id=s.player_id)])
        return self._player(state)

    async def increase_attribute(self, campaign_id: str, attribute_id: str) -> Actor:
        state = await self._change(
            campaign_id,
            lambda s: [IncreaseAttribute(actor_id=s.player_id, attribute_id=attribute_id)],
        )
        return self._player(state)

    @staticmethod
    def _player(state: GameState) -> Actor:
        return state.actors[state.player_id]

    async def increase_skill(self, campaign_id: str, skill_id: str) -> Actor:
        state = await self._change(
            campaign_id, lambda s: [IncreaseSkill(actor_id=s.player_id, skill_id=skill_id)]
        )
        return state.actors[state.player_id]

    async def action_suggestions(self, campaign_id: str) -> list[str]:
        """FP-015: exactly three suggestions, nothing changes."""
        state = self.state(campaign_id)
        req = StructuredRequest(
            purpose="suggestions",
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt("action_suggestions", state))],
            schema=ActionSuggestions,
        )
        return list((await self.gateway().complete_structured(req)).value.actions)

    def guidance(self, campaign_id: str) -> str:
        return self.state(campaign_id).player_guidance

    async def set_guidance(self, campaign_id: str, text: str) -> str:
        """FP-025: free text for the narrator, part of every prompt's game state."""
        state = await self._change(campaign_id, lambda _: [SetGuidance(text=text)])
        return state.player_guidance

    # --- quests and trackers (FP-090, FP-053) -------------------------------------------

    def quest_offers(self, campaign_id: str) -> list[Quest]:
        return list(self.state(campaign_id).quest_offers.values())

    async def answer_offer(self, campaign_id: str, quest_id: str, accept: bool) -> list[Quest]:
        state = await self._change(
            campaign_id, lambda _: [AnswerQuestOffer(quest_id=quest_id, accept=accept)]
        )
        return list(state.quests.values())

    async def complete_objective(self, campaign_id: str, quest_id: str, objective_id: str) -> Quest:
        """By hand (legacy quest editor): same path as a turn, rewards exactly once."""

        def commands(state: GameState) -> list[Command]:
            change = ObjectiveCompleted(
                type="objective_completed", quest_id=quest_id, objective_id=objective_id
            )
            try:
                return to_commands(state, change, self.rules_of(state))
            except RuleViolation as exc:
                raise invalid(exc) from exc

        state = await self._change(campaign_id, commands)
        return state.quests[quest_id]

    async def pause_quest(self, campaign_id: str, quest_id: str, paused: bool) -> Quest:
        state = await self._change(
            campaign_id, lambda _: [SetQuestPaused(quest_id=quest_id, paused=paused)]
        )
        return state.quests[quest_id]

    async def abandon_quest(self, campaign_id: str, quest_id: str) -> None:
        await self._change(campaign_id, lambda _: [RemoveQuest(quest_id=quest_id)])

    def trackers(self, campaign_id: str) -> list[Tracker]:
        return list(self.state(campaign_id).trackers.values())

    async def change_tracker(self, campaign_id: str, change: TrackerChange) -> list[Tracker]:
        def commands(state: GameState) -> list[Command]:
            try:
                return to_commands(state, change, self.rules_of(state))
            except (RuleViolation, ValidationError) as exc:
                rule = exc if isinstance(exc, RuleViolation) else RuleViolation("invalid", str(exc))
                raise invalid(rule) from exc

        state = await self._change(campaign_id, commands)
        return list(state.trackers.values())

    def actor(self, campaign_id: str, actor_id: str) -> Actor:
        state = self.state(campaign_id)
        found = state.actors.get(actor_id)
        if found is None or found.hidden_from_player:
            raise _not_found(f"actor {actor_id!r}")
        return found

    def points(self, campaign_id: str, actor_id: str) -> PointPools:
        """FP-033: free and total points, derived like every write path checks them."""
        state = self.state(campaign_id)
        found = self.actor(campaign_id, actor_id)
        registry = SkillRegistry(skills=state.skills)
        return point_pools(found, self.rules_of(state).character, registry)

    def sheet(self, campaign_id: str, actor_id: str | None = None) -> CharacterSheet:
        state = self.state(campaign_id)
        if actor_id is not None:
            self.actor(campaign_id, actor_id)  # 404 for unknown and hidden characters
        return character_sheet(state, self.rules_of(state), actor_id)

    def standings(self, campaign_id: str) -> list[Standing]:
        """FP-046: the player's standing with every faction and the tier it reaches."""
        state = self.state(campaign_id)
        player = state.actors[state.player_id]
        return [
            Standing(
                faction_id=f.id,
                value=(value := player.faction_standings.get(f.id, 0)),
                tier=reached_tier(f.reputation_tiers, value),
            )
            for f in state.factions.values()
        ]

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
        """Manual exit (FP-063); every way goes both ways: it gets its reverse edge unless it
        leads to an unexplored stub (that edge is added when the stub is expanded)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            origin = state.locations.get(request.from_location_id)
            commands: list[Command] = []
            target: Location | None = state.locations.get(request.to_location_id or "")
            if origin is not None and request.new_place is not None:
                place = request.new_place
                commands, target = new_place_commands(
                    state,
                    origin.id,
                    name=place.name,
                    description=place.description,
                    kind=place.kind,
                    minutes=request.travel_minutes,
                    rules=self.rules_of(state),
                )
                state = self.apply(state, commands)
            if origin is None or target is None or origin.id == target.id:
                raise invalid(RuleViolation("unknown_reference", "two different locations needed"))
            forward = exit_between(
                state, origin.id, target.id, request.name or target.name, request.travel_minutes
            )
            commands = [AddExit(exit=forward)]
            if not target.is_stub:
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
            self._may_travel(state, companion_ids)
            state = await self.generation(state).expand(state, exit.to_location_id)
            state = await self._arrive(
                state, exit.to_location_id, exit.travel_minutes, companion_ids, "move"
            )
            self.repo.save(campaign_id, state, campaign.version)
            return scene(state, self.rules_of(state))

    def fast_travel_preview(self, campaign_id: str, destination_id: str) -> Route:
        """FP-065, FAST-1: the shortest known route; nothing changes."""
        try:
            return fast_travel_route(self.state(campaign_id), destination_id)
        except RuleViolation as exc:
            raise invalid(exc) from exc

    async def fast_travel(
        self, campaign_id: str, destination_id: str, companion_ids: Sequence[str] = ()
    ) -> SceneView:
        """FP-065 (BUG-08 fixed): the server checks visited and reachable, travel takes the
        route's time, party and companions come along exactly once (FAST-2..4, FAST-7)."""
        async with self.exclusive(campaign_id):
            campaign, state = self.repo.load(campaign_id)
            try:
                route = fast_travel_route(state, destination_id)
            except RuleViolation as exc:
                raise invalid(exc) from exc
            self._may_travel(state, companion_ids)
            state = await self._arrive(
                state, destination_id, route.travel_minutes, companion_ids, "fast-travel"
            )
            self.repo.save(campaign_id, state, campaign.version)
            return scene(state, self.rules_of(state))

    async def travel_within_turn(
        self, state: GameState, destination_id: str, minutes: int, companion_ids: Sequence[str]
    ) -> GameState:
        """REG-3: a turn's action that sets out goes there like `move`/`fast_travel`, inside
        the turn's lock and before its narration; a stub destination is generated first."""
        self._may_travel(state, companion_ids)
        state = await self.generation(state).expand(state, destination_id)
        return await self._arrive(state, destination_id, minutes, companion_ids, None)

    def _may_travel(self, state: GameState, companion_ids: Sequence[str]) -> None:
        player = state.actors[state.player_id]
        if player.is_dead:
            raise invalid(RuleViolation("actor_dead", "the player is dead"))
        pending_choice(state, self.rules_of(state))
        for cid in companion_ids:
            c = state.actors.get(cid)
            if c is None or not c.is_npc or c.is_dead or c.location_id != player.location_id:
                raise invalid(RuleViolation("invalid_companion", f"{cid!r} cannot come along"))

    async def _arrive(
        self,
        state: GameState,
        target: str,
        minutes: int,
        companion_ids: Sequence[str],
        kind: str | None,
    ) -> GameState:
        """Leave (memories of those staying), move with the party and companions, let the
        time pass, visit, record (not with `kind=None`: a turn's narration tells it), resolve
        events that came due on the way."""
        player = state.actors[state.player_id]
        origin = player.location_id or ""
        last_visited = (
            state.locations[target].last_visited if state.locations[target].visited else None
        )
        party = [m for m in player.party_member_ids if state.actors[m].location_id == origin]
        followers = list(dict.fromkeys([*party, *companion_ids]))
        # FP-044: who stays behind remembers what happened here
        state = await Memories(self.gateway(), self.rules_of(state)).on_leave(
            state, origin, followers
        )
        # last here now, and who stays behind is seen (FP-028)
        commands: list[Command] = (
            [VisitLocation(location_id=origin, mode="leave")] if origin else []
        )
        commands += [MoveActor(actor_id=player.id, location_id=target)]
        commands += [MoveActor(actor_id=m, location_id=target) for m in followers]
        minutes = travel_minutes(state, minutes, self.rules_of(state).character)
        commands += [AdvanceTime(minutes=minutes), VisitLocation(location_id=target)]
        state = self.apply(state, commands)
        if kind is not None:
            entry = history_command(
                state, role=Role.SYSTEM, kind=kind, created_at=self.now(), location_id=target
            )
            state = self.apply(state, [entry])
        state = await self._hostile_arrival(state, target, last_visited)
        state = self.apply(state, [CheckHidden()])  # HIDE-7: a new place, a first look
        # ponytail: events due during travel resolve on arrival, without a turn budget;
        # `max_event_resolutions` bounds the calls.
        events = WorldEvents(self.gateway(), self.rules_of(state), self.now)
        state, _ = await events.resolve_due(state)
        return state

    async def _hostile_arrival(
        self, state: GameState, target: str, last_visited: GameTime | None
    ) -> GameState:
        """FP-073 (BUG-10 fixed): planned, generated and committed with this move; the roll
        uses the campaign RNG. Without an answer the arrival is skipped (logged), the move
        stands."""
        candidate = state.model_copy(deep=True)
        plan = plan_arrival(candidate, target, last_visited)
        if plan is None:
            return candidate  # the roll is part of the state either way
        rules = self.rules_of(candidate)
        faction = candidate.factions.get(plan.faction_id or "")

        req = StructuredRequest(
            purpose="generation",
            system=system_prompt(candidate.world, candidate.language),
            messages=[
                Message(
                    "user",
                    user_prompt(
                        "hostile_arrival",
                        candidate,
                        location=candidate.locations[target],
                        count=plan.count,
                        faction=faction,
                        abilities_per_level=rules.abilities_per_level,
                    ),
                )
            ],
            schema=HostileArrival,
        )
        try:
            answer = (await self.gateway().complete_structured(req)).value
        except AIError as exc:
            log.info("hostile_arrival_skipped", extra={"code": exc.code})
            return candidate
        plans = [
            p.model_copy(update={"faction": faction.name if faction else p.faction})
            for p in answer.npcs[: plan.count]  # more than there is room for: dropped
        ]
        try:
            commands = arrival_commands(candidate, target, plans, rules)
            candidate = apply_all(candidate, commands, rules)
        except RuleViolation as exc:
            log.info("hostile_arrival_rejected", extra={"code": exc.code})
            return candidate
        names = ", ".join(c.actor.name for c in commands if isinstance(c, AddActor))
        entry = history_command(
            candidate,
            role=Role.SYSTEM,
            kind="hostile-arrival",
            content=names,
            created_at=self.now(),
        )
        return self.apply(candidate, [entry])

    async def set_favorite(self, campaign_id: str, location_id: str, favorite: bool) -> Location:
        """FP-067."""
        state = await self._change(
            campaign_id, lambda _: [SetFavorite(location_id=location_id, favorite=favorite)]
        )
        return state.locations[location_id]

    def region_map(self, campaign_id: str, region_id: str | None) -> RegionMap:
        state = self.state(campaign_id)
        if region_id is None:
            here = state.actors[state.player_id].location_id
            region_id = state.locations[here].region_id if here else None
        if region_id not in state.regions:
            raise _not_found(f"region {region_id!r}")
        return region_map(state, region_id)

    def world_map(self, campaign_id: str) -> WorldMap:
        return world_map(self.state(campaign_id))
