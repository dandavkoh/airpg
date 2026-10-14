"""World generation (FP-060, FP-061, FP-062, FP-080, FP-027): start region, stub expansion,
region expansion and the game intro.

Each step is one structured AI call whose answer goes through `app/ai/proposals.py` and is
applied all-or-nothing. On any error the input state is returned unchanged to nobody: the
caller keeps its old state, so a stub stays a stub (FP-062, scenario REG-5).
"""

import logging
from collections.abc import Callable

from pydantic import BaseModel

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIGateway, AIInvalidOutput, Message, StructuredRequest, TextRequest
from app.ai.prompts import render
from app.ai.proposals import (
    apply_all,
    faction_commands,
    faction_problems,
    important_left,
    location_commands,
    location_problems,
    region_commands,
    region_problems,
    thing_commands,
)
from app.ai.schemas.generation import LocationDetails, NewGamePlan, RegionPlan
from app.core.progress import report
from app.domain.characters.actor import Ability
from app.domain.characters.attributes import default_attributes
from app.domain.characters.gear import default_gear_slots
from app.domain.commands import Command, GrantAbilities, Holder, RemoveRegionStub
from app.domain.errors import RuleViolation
from app.domain.ids import new_id
from app.domain.naming import name_problems, normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.world.calendar import Calendar
from app.domain.world.profile import WorldProfile

log = logging.getLogger(__name__)

GENERATION = "generation"


def _gear_slot_types() -> list[str]:
    return sorted({s.type for s in default_gear_slots().values()})


class GenerationService:
    def __init__(
        self, gateway: AIGateway, rules: CampaignRules | None = None, timeout: float | None = None
    ) -> None:
        self.gateway = gateway
        self.rules = rules or CampaignRules()
        self.timeout = timeout  # large plans take minutes on reasoning models

    async def _plan[T: BaseModel](
        self,
        schema: type[T],
        task: str,
        state: GameState,
        check: Callable[[T], list[str]],
        **context: object,
    ) -> T:
        req = StructuredRequest(
            purpose=GENERATION,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt(task, state, **context))],
            schema=schema,
            check=check,
            timeout=self.timeout,
            stream=True,  # minutes of reasoning: keep the connection busy
        )
        return (await self.gateway.complete_structured(req)).value

    def _apply(self, state: GameState, commands: list[Command]) -> GameState:
        try:
            return apply_all(state, commands, self.rules)
        except RuleViolation as exc:
            log.warning("generation_rejected", extra={"code": exc.code, "error": str(exc)[:500]})
            raise AIInvalidOutput(f"{GENERATION}: rejected ({exc.code})", [str(exc)]) from exc

    async def new_world(self, skeleton: GameState) -> GameState:
        """Start region, the player's starting items and the expanded start location. The
        player is not placed yet (the caller moves them)."""
        report("region")
        player = skeleton.actors[skeleton.player_id]
        new_factions = max(0, skeleton.world.default_faction_count - len(skeleton.factions))

        def check(plan: NewGamePlan) -> list[str]:
            items = name_problems(
                "item", [t.name for t in plan.player_items], [], skeleton.language
            )
            names = [normalize(a.name) for a in plan.player_abilities]
            abilities = [] if len(set(names)) == len(names) else ["ability names must be unique"]
            per_level = self.rules.abilities_per_level
            abilities += [
                f"give at most {per_level} abilities for level {lvl}"
                for lvl in {a.level for a in plan.player_abilities}
                if sum(a.level == lvl for a in plan.player_abilities) > per_level
            ]
            abilities += [
                f"ability {a.name!r}: level {a.level} is above the player's level"
                for a in plan.player_abilities
                if a.level > player.level
            ]
            return (
                abilities
                + region_problems(skeleton, plan.region, None)
                + [p for p in items if "already used" not in p]
                + faction_problems(skeleton, plan, new_factions, self.rules)
            )

        plan = await self._plan(
            NewGamePlan,
            "new_game",
            skeleton,
            check,
            player=player,
            world=skeleton.world,
            region_name="the starting region",
            region_description=skeleton.world.starting_location_instructions
            or skeleton.world.description,
            entered_from=None,
            gear_slots=_gear_slot_types(),
            seasons=[s.name for s in skeleton.calendar.seasons],
            factions=list(skeleton.factions.values()),
            new_factions=new_factions,
            reputation_range=self.rules.starting_reputation,
            abilities_per_level=self.rules.abilities_per_level,
        )
        grant = GrantAbilities(
            actor_id=player.id,
            abilities=[Ability(**a.model_dump()) for a in plan.player_abilities],
            required=self.rules.abilities_per_level,
        )
        candidate = self._apply(
            skeleton.model_copy(deep=True), [*faction_commands(skeleton, plan), grant]
        )
        region_id = new_id(
            plan.region_name, {*candidate.regions, *candidate.region_stubs}, "region"
        )
        level = skeleton.world.starting_level
        commands = region_commands(
            candidate,
            plan.region,
            region_id=region_id,
            name=plan.region_name,
            parent_id=None,
            faction_id=None,
            level=level,
            entrance=None,
            rules=self.rules,
        )
        holder = Holder(kind="actor", id=player.id)
        commands += thing_commands(candidate, plan.player_items, holder, level)
        state = self._apply(candidate, commands)
        entrance = state.regions[region_id].entrance_location_id
        assert entrance is not None
        return await self.expand(state, entrance)

    async def expand(self, state: GameState, location_id: str) -> GameState:
        """A stub becomes a full location exactly once; a region-entry stub first gets its
        region. Returns a new state; `state` is never changed."""
        location = state.locations[location_id]
        if not location.is_stub:
            return state
        if location.stub and location.stub.region_stub_id:
            state = await self._expand_region(state, location.stub.region_stub_id)
            location = state.locations[location_id]
        origin_id = location.stub.origin_location_id if location.stub else None
        report("location", name=location.name)
        existing = [
            (e, state.locations[e.to_location_id])
            for e in state.exits.values()
            if e.from_location_id == location_id
        ] + [
            (e, state.locations[e.from_location_id])
            for e in state.exits.values()
            if e.to_location_id == location_id
        ]
        region_id = location.region_id
        details = await self._plan(
            LocationDetails,
            "expand_location",
            state,
            lambda d: location_problems(state, d, region_id, location_id),
            location=location,
            origin=state.locations.get(origin_id or ""),
            existing_exits=existing,
            attributes=list(default_attributes()),
            gear_slots=_gear_slot_types(),
            important_left=important_left(state, region_id),
        )
        candidate = state.model_copy(deep=True)  # the commands roll rarities with its rng
        commands = location_commands(candidate, location_id, details, self.rules)
        return self._apply(candidate, commands)

    async def _expand_region(self, state: GameState, stub_id: str) -> GameState:
        stub = state.region_stubs[stub_id]
        report("region", name=stub.name)
        entrance = state.locations[stub.entrance_stub_id]
        # a vehicle region is entered where it stands now, not where it was generated
        docked = entrance.vehicle.current_destination_id if entrance.vehicle else None
        origin = state.locations[docked or stub.exit_location_id]
        plan = await self._plan(
            RegionPlan,
            "generate_region",
            state,
            lambda p: region_problems(state, p, entrance.id),
            region_name=stub.name,
            region_description=stub.description,
            entered_from=origin.name,
            seasons=[s.name for s in state.calendar.seasons],
        )
        source = state.regions.get(stub.source_region_id)
        level = (source.average_level if source else 1) + stub.relative_level
        level = max(1, min(self.rules.character.max_level, level))
        commands = region_commands(
            state,
            plan,
            region_id=stub.id,
            name=stub.name,
            parent_id=stub.parent_region_id,
            faction_id=stub.controlling_faction_id,
            level=level,
            entrance=entrance,
            rules=self.rules,
        )
        return self._apply(state, [*commands, RemoveRegionStub(stub_id=stub.id)])

    async def calendar(self, world: WorldProfile) -> Calendar:
        """FP-070: legacy `calendar-generator.xml.njk`; the `Calendar` validators (indices
        exist, days fit the months) drive the repair retry."""
        req = StructuredRequest(
            purpose=GENERATION,
            system=system_prompt(world, world.language),
            messages=[Message("user", render("tasks/generate_calendar.j2", world=world))],
            schema=Calendar,
            timeout=self.timeout,
            stream=True,
        )
        return (await self.gateway.complete_structured(req)).value

    async def intro(self, state: GameState) -> str:
        """Opening narration (FP-027)."""
        report("intro")
        req = TextRequest(
            purpose="narration",
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt("intro", state))],
            timeout=self.timeout,
            stream=True,
        )
        return (await self.gateway.complete_text(req)).text.strip()
