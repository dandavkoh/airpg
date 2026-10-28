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
    draft_faction_problems,
    draft_factions,
    faction_commands,
    faction_problems,
    important_left,
    location_commands,
    location_problems,
    region_commands,
    region_problems,
    thing_commands,
    thing_problems,
)
from app.ai.schemas.generation import (
    MAX_START_SPELLS,
    LocationDetails,
    NewFactionsPlan,
    RegionPlan,
    SpellPlan,
    StartKit,
    StartRegionPlan,
)
from app.ai.schemas.world_profile import DRAFTS, FactionsDraft, ProfileSection
from app.core.progress import report
from app.domain.characters.actor import Ability
from app.domain.characters.attributes import default_attributes
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.spells import Spell
from app.domain.commands import Command, GrantAbilities, Holder, LearnSpell, RemoveRegionStub
from app.domain.errors import RuleViolation
from app.domain.ids import new_id
from app.domain.naming import name_problems, normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.world.calendar import Calendar
from app.domain.world.profile import WorldProfile

log = logging.getLogger(__name__)

GENERATION = "generation"

# the profile's text the AI fits a drafted section to (FP-150)
_PROFILE_CONTEXT = {
    "name",
    "description",
    "theme",
    "genre",
    "tone",
    "magic_level",
    "tech_level",
    "starting_location_type",
    "currency_name",
    "available_classes",
    "available_races",
    "default_player_description",
}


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
        )
        return (await self.gateway.complete_structured(req)).value

    def _apply(self, state: GameState, commands: list[Command]) -> GameState:
        try:
            return apply_all(state, commands, self.rules)
        except RuleViolation as exc:
            log.warning("generation_rejected", extra={"code": exc.code, "error": str(exc)[:500]})
            raise AIInvalidOutput(f"{GENERATION}: rejected ({exc.code})", [str(exc)]) from exc

    async def new_world(self, skeleton: GameState) -> GameState:
        """The start in three small answers (B8 smoke: one plan for everything was too much for
        a small model, and one empty or wrongly nested answer lost all of it): new factions if
        the profile wants more, the start region, the player's starting kit; then the expanded
        start location. Each answer is checked and repaired on its own; nothing is stored
        before the caller has it all. The player is not placed yet (the caller moves them)."""
        player = skeleton.actors[skeleton.player_id]
        state = skeleton.model_copy(deep=True)
        wanted = max(0, state.world.default_faction_count - len(state.factions))
        if wanted:
            report("factions")
            made = await self._plan(
                NewFactionsPlan,
                "new_factions",
                state,
                lambda p: faction_problems(state, p.factions, [], wanted, self.rules),
                new_factions=wanted,
                factions=list(state.factions.values()),
            )
            state = self._apply(state, faction_commands(state, made.factions, []))

        report("region")
        region = await self._plan(
            StartRegionPlan,
            "start_region",
            state,
            lambda p: region_problems(state, p, None),
            player=player,
            world=state.world,
            region_name="the starting region",
            region_description=state.world.starting_location_instructions
            or state.world.description,
            entered_from=None,
            seasons=[s.name for s in state.calendar.seasons],
        )
        region_id = new_id(region.name, {*state.regions, *state.region_stubs}, "region")
        level = state.world.starting_level
        state = self._apply(
            state,
            region_commands(
                state,
                region,
                region_id=region_id,
                name=region.name,
                parent_id=None,
                faction_id=None,
                level=level,
                entrance=None,
                rules=self.rules,
            ),
        )

        report("kit")
        start_abilities = self.rules.abilities_per_level * self.rules.ability_schedule.count(
            player.level
        )

        def check(kit: StartKit) -> list[str]:
            items = name_problems("item", [t.name for t in kit.player_items], [], state.language)
            names = [normalize(a.name) for a in kit.player_abilities]
            problems = [] if len(set(names)) == len(names) else ["ability names must be unique"]
            most = start_abilities
            if len(kit.player_abilities) > most:
                problems.append(f"give at most {most} abilities in all")
            spells = [normalize(s.name) for s in kit.player_spells]
            if len(set(spells)) != len(spells):
                problems.append("spell names must be unique")
            problems += [p for p in items if "already used" not in p] + thing_problems(
                kit.player_items
            )
            return problems + faction_problems(state, [], kit.faction_standings, 0, self.rules)

        kit = await self._plan(
            StartKit,
            "start_kit",
            state,
            check,
            player=player,
            region=state.regions[region_id],
            gear_slots=_gear_slot_types(),
            factions=list(state.factions.values()),
            reputation_range=self.rules.starting_reputation,
            start_abilities=start_abilities,
            magic=state.world.magic_level,
            max_spells=MAX_START_SPELLS,
        )
        grant = GrantAbilities(
            actor_id=player.id,
            abilities=[Ability(**a.model_dump()) for a in kit.player_abilities],
            required=self.rules.abilities_per_level,
        )
        holder = Holder(kind="actor", id=player.id)
        commands = [*faction_commands(state, [], kit.faction_standings), grant]
        commands += _start_spells(player.id, kit.player_spells)
        commands += thing_commands(state, kit.player_items, holder, level)
        state = self._apply(state, commands)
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
            abilities_per_level=self.rules.abilities_per_level,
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
        )
        return (await self.gateway.complete_structured(req)).value

    async def profile_section(
        self, world: WorldProfile, section: ProfileSection, instructions: str
    ) -> WorldProfile:
        """FP-150: one section of a world profile drafted by AI after the user's wishes; the
        other fields stay. Nothing is stored."""
        current = {
            key: value for key, value in world.model_dump(include=_PROFILE_CONTEXT).items() if value
        }
        if world.default_factions:
            current["factions"] = ", ".join(f.name for f in world.default_factions)
        draft = DRAFTS[section]
        req = StructuredRequest(
            purpose=GENERATION,
            system=system_prompt(world, world.language),
            messages=[
                Message(
                    "user",
                    render(
                        "tasks/world_profile_section.j2",
                        section=section,
                        current=current,
                        instructions=instructions.strip(),
                    ),
                )
            ],
            schema=draft,
            check=lambda d: (
                draft_faction_problems(d.factions) if isinstance(d, FactionsDraft) else []
            ),
            timeout=self.timeout,
        )
        value = (await self.gateway.complete_structured(req)).value
        if isinstance(value, FactionsDraft):
            return world.model_copy(update={"default_factions": draft_factions(value.factions)})
        return world.model_copy(update=value.model_dump())

    async def intro(self, state: GameState) -> str:
        """Opening narration (FP-027)."""
        report("intro")
        req = TextRequest(
            purpose="narration",
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt("intro", state))],
            timeout=self.timeout,
        )
        return (await self.gateway.complete_text(req)).text.strip()


def _start_spells(player_id: str, plans: list[SpellPlan]) -> list[Command]:
    """FP-182: the spells a magic-working character starts with, each learned like in the story."""
    taken: set[str] = set()
    commands: list[Command] = []
    for plan in plans:
        spell_id = new_id(plan.name, taken, "spell")
        taken.add(spell_id)
        spell = Spell.model_validate({"id": spell_id, **plan.model_dump()})
        commands.append(LearnSpell(actor_id=player_id, spell=spell))
    return commands
