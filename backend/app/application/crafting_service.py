"""Items: stacks, containers and crafting (FP-081, FP-082, FP-083). Source: `api.js`
`POST /api/craft` (~42961-44450), `/api/things/:id/{split-stack,merge-stacks,give,drop,
container/*}`, `/api/things/combine-stacks`, `ContainerContentsGeneration.js`.

Crafting in all four modes (craft, process, salvage, harvest) is two AI calls: is it
plausible and which check decides (step 1), the rules roll it, then what the rolled degree
produces with prose (step 2). The domain checks every input, output and the station; an
implausible attempt changes nothing but the history.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIGateway, Message, StructuredRequest
from app.ai.proposals import apply_all, history_command, module_command
from app.ai.schemas.crafting import (
    ContainerContents,
    CraftCheck,
    CraftedThing,
    CraftResult,
    OpenCheck,
)
from app.ai.schemas.intent import SkillCheck
from app.domain.characters.actor import check_side
from app.domain.characters.attributes import default_attributes
from app.domain.characters.gear import default_gear_slots
from app.domain.characters.skills import SkillRegistry
from app.domain.commands import (
    AddThing,
    AdvanceTime,
    ChangeCurrency,
    Command,
    Holder,
    InstallImplant,
    MergeStacks,
    MoveThing,
    RemoveImplant,
    RemoveModule,
    RemoveThing,
    SplitStack,
    UpdateThing,
    held,
    holder_of,
)
from app.domain.errors import RuleViolation
from app.domain.fields import Label, LongText, Name
from app.domain.ids import Id, new_id, slugify
from app.domain.items.handling import reach, scene_of, usable
from app.domain.items.rarity import rarities, rarity_of, scale_attribute_bonuses
from app.domain.items.thing import Thing, ThingKind
from app.domain.modifiers import external_modifiers
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.checks import (
    CheckResult,
    CriticalMode,
    Degree,
    Difficulty,
    bounded_circumstance,
    resolve_check,
)
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.story.history import Role

CRAFTING = "crafting"  # AI purpose
Mode = Literal["craft", "process", "salvage", "harvest"]
_SUCCESSES = {Degree.SUCCESS, Degree.MAJOR_SUCCESS, Degree.CRITICAL_SUCCESS}


class CraftRequest(BaseModel):
    mode: Mode = "craft"
    station_id: Id | None = Field(None, description="Crafting or processing station here.")
    input_ids: list[Id] = Field(default=[], max_length=10, description="Selected inputs.")
    target_id: Id | None = Field(None, description="Salvage or harvest target.")
    intended_name: Name | None = None
    intended_kind: ThingKind = ThingKind.ITEM
    notes: LongText = Field("", max_length=2000)


class CraftOutcome(BaseModel):
    mode: Mode
    plausible: bool
    reason: Label = ""
    roll: CheckResult | None = None
    degree: Degree | None = None
    consumed_ids: list[Id] = []
    created_ids: list[Id] = []
    minutes: int = 0
    prose: str = ""


class OpenResult(BaseModel):
    opened: bool
    reason: Label = ""
    roll: CheckResult | None = None
    content_ids: list[Id] = []


class Selection(BaseModel):
    """A validated crafting request: the things exist, are within reach and usable."""

    station: Thing | None = None
    target: Thing | None = None
    inputs: list[Thing] = []


def select(state: GameState, request: CraftRequest) -> Selection:
    if len(set(request.input_ids)) != len(request.input_ids):
        raise RuleViolation("duplicate_id", "each input only once")
    station = None
    if request.station_id is not None:
        station = state.things.get(request.station_id)
        if station is None:
            raise RuleViolation("unknown_reference", f"unknown station {request.station_id!r}")
        reach(state, station.id)
        wanted = (
            station.is_processing_station
            if request.mode == "process"
            else station.is_crafting_station
        )
        if request.mode in ("craft", "process") and not wanted:
            raise RuleViolation("not_a_station", f"{station.name!r} is no {request.mode} station")
    target = None
    if request.mode in ("salvage", "harvest"):
        if request.target_id is None:
            raise RuleViolation("target_required", f"{request.mode} needs a target")
        target = state.things.get(request.target_id)
        if target is None:
            raise RuleViolation("unknown_reference", f"unknown target {request.target_id!r}")
        if request.mode == "harvest":
            reach(state, target.id)
            if not target.is_harvestable:
                raise RuleViolation("not_harvestable", f"{target.name!r} is not harvestable")
        else:
            usable(state, target.id)
    elif request.target_id is not None:
        raise RuleViolation("invalid_action", "only salvage and harvest have a target")
    inputs = []
    for thing_id in request.input_ids:
        if thing_id not in state.things:
            raise RuleViolation("unknown_reference", f"unknown input {thing_id!r}")
        if thing_id in (request.station_id, request.target_id):
            raise RuleViolation("invalid_action", f"{thing_id!r} cannot be an input as well")
        usable(state, thing_id)
        inputs.append(state.things[thing_id])
    return Selection(station=station, target=target, inputs=inputs)


def result_problems(result: CraftResult, selection: Selection, rules: CampaignRules) -> list[str]:
    allowed = {t.id for t in selection.inputs}
    problems = [
        f"consumed {i!r} is not a selected input" for i in result.consumed_ids if i not in allowed
    ]
    if len(set(result.consumed_ids)) != len(result.consumed_ids):
        problems.append("each input can be consumed only once")
    if result.minutes > rules.max_minutes_per_turn:
        problems.append(f"minutes must be at most {rules.max_minutes_per_turn}")
    known = {normalize(r.label) for r in rarities().values()} | set(rarities())
    for c in result.created:
        if c.rarity and normalize(c.rarity) not in known:
            problems.append(f"{c.name!r}: unknown rarity {c.rarity!r}")
        if c.gear_slot and slugify(c.gear_slot) not in {
            s.type for s in default_gear_slots().values()
        }:
            problems.append(f"{c.name!r}: unknown gear_slot {c.gear_slot!r}")
        if unknown := set(c.attribute_bonuses) - set(default_attributes()):
            problems.append(f"{c.name!r}: unknown attributes {sorted(unknown)}")
    return problems


def created_thing(
    plan: CraftedThing, id: str, level: int, kind: ThingKind, rng: Rng | None = None
) -> Thing:
    scenery = kind is ThingKind.SCENERY or plan.kind is ThingKind.SCENERY
    gear = None if scenery or not plan.gear_slot else slugify(plan.gear_slot)
    rarity = None if scenery else rarity_of(plan.rarity).label
    return Thing(
        id=id,
        name=plan.name,
        kind=ThingKind.SCENERY if scenery else ThingKind.ITEM,
        description=plan.description,
        short_description=plan.short_description,
        item_type=plan.item_type,
        gear_slot=gear,
        value=plan.value,
        weight=plan.weight,
        level=level,
        rarity=rarity,
        attribute_bonuses=scale_attribute_bonuses(plan.attribute_bonuses, rarity, level, rng)
        if gear
        else {},
    )


def contents_problems(container: Thing, contents: ContainerContents) -> list[str]:
    """Legacy `validateGeneratedContainerContentsAgainstSeeds`: the same names and counts."""
    want = sorted((normalize(s.name), s.count) for s in container.content_seeds)
    got = sorted((normalize(t.name), t.count) for t in contents.things)
    if want != got:
        seeds = [f"{s.name} x{s.count}" for s in container.content_seeds]
        return [f"give exactly these things with these counts: {', '.join(seeds)}"]
    return []


class Items:
    """Use cases on things; the caller holds the campaign lock and saves the result."""

    def __init__(
        self, gateway: Callable[[], AIGateway], rules: CampaignRules, now: Callable[[], datetime]
    ) -> None:
        self.gateway, self.rules, self.now = gateway, rules, now

    def _apply(self, state: GameState, commands: list[Command]) -> GameState:
        return apply_all(state, commands, self.rules)

    async def _ask[T: BaseModel](
        self,
        schema: type[T],
        task: str,
        state: GameState,
        check: Callable[[T], list[str]] | None = None,
        **ctx: object,
    ) -> T:
        req = StructuredRequest(
            purpose=CRAFTING,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt(task, state, **ctx))],
            schema=schema,
            check=check,
        )
        return (await self.gateway().complete_structured(req)).value

    def _roll(self, state: GameState, check: SkillCheck, mode: CriticalMode) -> CheckResult:
        player = state.actors[state.player_id]
        here = state.locations[player.location_id or ""]
        skill = SkillRegistry(skills=state.skills).find(check.skill) if check.skill else None
        attribute = next(
            (
                a
                for a in player.attributes
                if check.attribute and normalize(a) == normalize(check.attribute)
            ),
            None,
        )
        amounts = [m.amount for m in check.circumstance_modifiers]
        try:
            bounded_circumstance(
                amounts,
                self.rules.checks.max_circumstance_entry,
                self.rules.checks.max_circumstance_total,
            )
        except RuleViolation:
            amounts = []  # BUG-05: out-of-range modifiers are dropped
        side = check_side(
            player,
            self.rules.character,
            skill=skill.id if skill else None,
            attribute=attribute,
            modifiers=external_modifiers(state, player),
        )
        return resolve_check(
            self.rules.checks,
            state.rng,
            level=here.base_level,
            difficulty=check.difficulty or Difficulty.MEDIUM,
            side=side,
            circumstances=amounts,
            mode=mode,
        )

    # --- crafting (FP-083) ---------------------------------------------------------------

    async def craft(
        self, state: GameState, request: CraftRequest
    ) -> tuple[GameState, CraftOutcome]:
        selection = select(state, request)
        context = {
            "mode": request.mode,
            "station": selection.station,
            "target": selection.target,
            "inputs": selection.inputs,
            "intended_name": request.intended_name,
            "intended_kind": request.intended_kind.value,
        }

        def plausible_check(answer: CraftCheck) -> list[str]:
            if answer.type == "plausible" and (answer.check is None or answer.check.opposed):
                return ["a plausible attempt needs an unopposed check (difficulty)"]
            return []

        verdict = await self._ask(
            CraftCheck,
            "craft_check",
            state,
            plausible_check,
            skills=[s.label for s in state.skills.values()],
            notes=request.notes,
            **context,
        )
        if verdict.type == "implausible" or verdict.check is None:
            state = self._log(state, request, verdict.reason, Role.SYSTEM, "plausibility")
            return state, CraftOutcome(mode=request.mode, plausible=False, reason=verdict.reason)
        candidate = state.model_copy(deep=True)
        roll = self._roll(candidate, verdict.check, CriticalMode.CRAFTING)
        degree = roll.degree
        if verdict.check.difficulty is Difficulty.TRIVIAL and degree not in _SUCCESSES:
            degree = Degree.SUCCESS  # legacy: a trivial attempt always succeeds
        result = await self._ask(
            CraftResult,
            "craft_result",
            candidate,
            lambda r: result_problems(r, selection, self.rules),
            degree=degree.value,
            **context,
        )
        commands = self._craft_commands(candidate, request, selection, result)
        candidate = self._apply(candidate, commands)
        candidate = self._log(candidate, request, result.prose.strip(), Role.ASSISTANT, "crafting")
        created = [c.thing.id for c in commands if isinstance(c, AddThing)]
        consumed = [c.thing_id for c in commands if isinstance(c, RemoveThing)]
        return candidate, CraftOutcome(
            mode=request.mode,
            plausible=True,
            reason=verdict.reason,
            roll=roll,
            degree=degree,
            consumed_ids=consumed,
            created_ids=created,
            minutes=result.minutes,
            prose=result.prose.strip(),
        )

    def _craft_commands(
        self, state: GameState, request: CraftRequest, selection: Selection, result: CraftResult
    ) -> list[Command]:
        player = state.actors[state.player_id]
        here = player.location_id or ""
        consumed = list(result.consumed_ids)
        if request.mode == "salvage" and selection.target and selection.target.id not in consumed:
            consumed.append(selection.target.id)  # legacy: salvage uses the target up
        commands: list[Command] = [
            RemoveThing(thing_id=thing_id, count=1, holder=holder_of(state, thing_id))
            for thing_id in consumed
        ]
        sources = [*selection.inputs, *([selection.target] if selection.target else [])]
        level = max([t.level for t in sources], default=state.locations[here].base_level)
        taken = set(state.things)
        for plan in result.created:
            thing_id = new_id(plan.name, taken, "thing")
            taken.add(thing_id)
            thing = created_thing(
                plan,
                thing_id,
                level,
                request.intended_kind if request.mode == "craft" else ThingKind.ITEM,
                state.rng,
            )
            holder = (
                Holder(kind="location", id=here)
                if thing.kind is ThingKind.SCENERY
                else Holder(kind="actor", id=player.id)
            )
            commands.append(AddThing(thing=thing, count=plan.count, holder=holder))
        if request.mode == "harvest" and selection.target:
            names = [*selection.target.harvested_items, *(p.name for p in result.created)]
            commands.append(
                UpdateThing(
                    thing=selection.target.model_copy(
                        update={
                            "last_harvested": state.time.plus(result.minutes),
                            "harvested_items": names[-20:],
                        }
                    )
                )
            )
        commands.append(AdvanceTime(minutes=result.minutes))
        return commands

    def _log(
        self, state: GameState, request: CraftRequest, text: str, role: Role, kind: str
    ) -> GameState:
        what = request.intended_name or request.mode
        entry = history_command(
            state,
            role=Role.USER,
            kind="crafting-input",
            content=f"{request.mode}: {what}",
            created_at=self.now(),
        )
        state = self._apply(state, [entry])
        return self._apply(
            state,
            [history_command(state, role=role, kind=kind, content=text, created_at=self.now())],
        )

    # --- containers (FP-082) --------------------------------------------------------------

    async def open(
        self, state: GameState, container_id: str, action: str
    ) -> tuple[GameState, OpenResult]:
        """Opens a container: a locked one needs a check; pending seeds become real things."""
        container = state.things.get(container_id)
        if container is None or not container.is_container:
            raise RuleViolation("unknown_reference", f"no container {container_id!r}")
        reach(state, container_id)
        roll = None
        if container.requires_check_to_open:
            if not action.strip():
                raise RuleViolation("action_required", "say how you try to open it")
            player = state.actors[state.player_id]
            verdict = await self._ask(
                OpenCheck,
                "open_container",
                state,
                container=container,
                action=action,
                character_name=player.name,
                skills=[s.label for s in state.skills.values()],
            )
            if verdict.type == "implausible":
                return state, OpenResult(opened=False, reason=verdict.reason)
            state = state.model_copy(deep=True)
            if verdict.check is not None and verdict.type == "plausible":
                roll = self._roll(state, verdict.check, CriticalMode.NORMAL)
                if not roll.degree.success:
                    return state, OpenResult(opened=False, reason=verdict.reason, roll=roll)
            container = container.model_copy(update={"requires_check_to_open": False})
            state = self._apply(state, [UpdateThing(thing=container)])
        created: list[str] = []
        if container.content_seeds:
            contents = await self._ask(
                ContainerContents,
                "container_contents",
                state,
                lambda c: contents_problems(container, c),
                container=container,
                gear_slots=sorted({s.type for s in default_gear_slots().values()}),
            )
            holder = Holder(kind="container", id=container.id)
            taken = set(state.things)
            commands: list[Command] = []
            for plan in contents.things:
                thing_id = new_id(plan.name, taken, "thing")
                taken.add(thing_id)
                thing = created_thing(plan, thing_id, container.level, ThingKind.ITEM, state.rng)
                commands.append(AddThing(thing=thing, count=plan.count, holder=holder))
                created.append(thing_id)
            state = self._apply(state, commands)
            emptied = state.things[container.id].model_copy(update={"content_seeds": []})
            state = self._apply(state, [UpdateThing(thing=emptied)])
        return state, OpenResult(opened=True, roll=roll, content_ids=created)

    # --- stacks and moving things (FP-081) -------------------------------------------------

    def move(self, state: GameState, thing_id: str, target: Holder, count: int) -> GameState:
        """Give, drop, pick up, put into or take out of a container; one rule set."""
        source = reach(state, thing_id)
        here = state.actors[state.player_id].location_id
        if target.kind == "actor":
            other = state.actors.get(target.id)
            if other is None or other.location_id != here or other.is_dead:
                raise RuleViolation("not_present", f"{target.id!r} is not here")
        elif target.kind == "location":
            if target.id != here:
                raise RuleViolation("not_present", "things can only be put down here")
        else:
            box = state.things.get(target.id)
            if box is None or not box.is_container or scene_of(state, reach(state, box.id)) != here:
                raise RuleViolation("unknown_reference", f"no container {target.id!r} here")
            if box.requires_check_to_open:
                raise RuleViolation("closed", f"{box.name!r} has to be opened first")
        stack = state.things[thing_id]
        if target.kind == "actor" and stack.kind is ThingKind.SCENERY:
            raise RuleViolation("invalid_holder", "scenery cannot be carried")
        available = held(state, source)[thing_id]
        split = new_id(stack.name, state.things, "thing") if count < available else None
        command = MoveThing(
            thing_id=thing_id, count=count, source=source, target=target, new_id=split
        )
        return self._apply(state, [command])

    def split(self, state: GameState, thing_id: str, count: int) -> GameState:
        holder = usable(state, thing_id)
        new = new_id(state.things[thing_id].name, state.things, "thing")
        return self._apply(
            state, [SplitStack(thing_id=thing_id, count=count, holder=holder, new_id=new)]
        )

    def merge(self, state: GameState, keep_id: str, merge_ids: list[str]) -> GameState:
        holder = usable(state, keep_id)
        for mid in merge_ids:
            if usable(state, mid) != holder:
                raise RuleViolation("different_holders", "stacks must lie in the same place")
        return self._apply(
            state, [MergeStacks(keep_id=keep_id, merge_ids=merge_ids, holder=holder)]
        )


def install_module(
    state: GameState, base_id: str, module_id: str, slot_type: str | None, rules: CampaignRules
) -> GameState:
    """FP-180 workbench: both things within the player's reach."""
    for thing_id in (base_id, module_id):
        reach(state, thing_id)
    return apply_all(state, [module_command(state, base_id, module_id, slot_type)], rules)


def remove_module(
    state: GameState, base_id: str, module_id: str, rules: CampaignRules
) -> GameState:
    reach(state, base_id)
    return apply_all(state, [RemoveModule(base_id=base_id, module_id=module_id)], rules)


def set_implant(state: GameState, item_id: str, install: bool, rules: CampaignRules) -> GameState:
    """FP-181 for the player."""
    command: Command = (
        InstallImplant(actor_id=state.player_id, item_id=item_id, capacity=rules.implant_capacity)
        if install
        else RemoveImplant(actor_id=state.player_id, item_id=item_id)
    )
    return apply_all(state, [command], rules)


class Conversion(BaseModel):
    """FP-086 (legacy `resolveThingCurrencyConversion`): value per piece x the whole stack."""

    thing_id: Id
    name: str
    count: int
    unit_value: int
    total_value: int


def currency_conversion(state: GameState, thing_id: str) -> Conversion:
    """Only an item the player carries, with a value, and an empty container (409 rules)."""
    thing = state.things.get(thing_id)
    count = state.actors[state.player_id].inventory.get(thing_id)
    if thing is None or count is None:
        raise RuleViolation("not_carried", f"the player does not carry {thing_id!r}")
    if thing.kind is not ThingKind.ITEM:
        raise RuleViolation("not_an_item", "only items can be converted to currency")
    if thing.is_container and (thing.contents or thing.content_seeds):
        raise RuleViolation("container_not_empty", f"empty {thing.name!r} first")
    if thing.value is None:
        raise RuleViolation("no_value", f"{thing.name!r} has no value")
    return Conversion(
        thing_id=thing.id,
        name=thing.name,
        count=count,
        unit_value=thing.value,
        total_value=thing.value * count,
    )


def convert_to_currency(
    state: GameState, thing_id: str, expected: Conversion, rules: CampaignRules
) -> tuple[GameState, Conversion]:
    """The whole stack goes, the player gets its value, in one step. `expected` is what the
    player confirmed; a changed stack or value is a conflict (legacy confirmation, 409)."""
    conversion = currency_conversion(state, thing_id)
    if conversion != expected:
        raise RuleViolation("conversion_changed", "the stack or its value changed; review again")
    holder = Holder(kind="actor", id=state.player_id)
    commands: list[Command] = [
        RemoveThing(thing_id=thing_id, count=conversion.count, holder=holder),
        ChangeCurrency(actor_id=state.player_id, delta=conversion.total_value),
    ]
    return apply_all(state, commands, rules), conversion
