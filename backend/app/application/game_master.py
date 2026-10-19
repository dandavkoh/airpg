"""Game master tools (FP-162, FP-105, FP-167, FP-161, FP-166). Source: `slashcommands/*.js`.

Every tool needs `CampaignRules.game_master_mode` (403 otherwise) and changes the state only
through domain commands, so the invariants hold as for a turn. The client turns slash
commands into these calls (FP-160); targets are ids, not names. Each tool leaves an `admin`
entry in the history, like the visible legacy replies.
"""

import json
import logging
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIError, Message, StructuredRequest
from app.ai.proposals import history_command
from app.ai.schemas.generation import NpcProgression
from app.application.campaign_service import (
    CampaignService,
    SceneView,
    require_game_master,
    scene,
)
from app.application.world_events import WorldEvents
from app.core.errors import AppError, ErrorCode
from app.domain.characters.abilities import missing_levels
from app.domain.characters.actor import (
    Ability,
    Actor,
    Personality,
    Sighting,
    attribute_growth,
    point_pools,
)
from app.domain.characters.needs import default_need_bars
from app.domain.characters.skills import SkillRegistry
from app.domain.commands import (
    AddQuest,
    AddThing,
    AdvanceTime,
    AwardXp,
    Command,
    ForgetAbilities,
    GrantAbilities,
    Holder,
    IncreaseSkill,
    MoveActor,
    MoveThing,
    RaiseAttributes,
    RemoveQuest,
    ResetSkills,
    Revive,
    SetCondition,
    SetLastSeen,
    SetLevel,
    SetNeed,
    SetRules,
    UpdateActor,
    VisitLocation,
    held,
    holder_of,
)
from app.domain.errors import RuleViolation
from app.domain.fields import Count, Label, Level, Name, Text
from app.domain.ids import Id
from app.domain.items.thing import Thing
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Role, SceneSummary
from app.domain.story.quests import Quest
from app.domain.world.time import GameTime

log = logging.getLogger(__name__)


class _Tool(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ActorTool(_Tool):
    actor_id: Id | None = Field(None, description="Default: the player.")


class AwardXpTool(_ActorTool):
    type: Literal["award_xp"]
    amount: int = Field(gt=0, le=1_000_000, description="Raw XP, not capped (legacy).")


class HealTool(_ActorTool):
    type: Literal["heal"]


class KillTool(_ActorTool):
    type: Literal["kill"]
    actor_id: Id = Field(description="An NPC.")


class IncapacitateTool(_ActorTool):
    type: Literal["incapacitate"]
    actor_id: Id = Field(description="An NPC.")


class SetLevelTool(_ActorTool):
    type: Literal["set_level"]
    level: Level


class SetNeedTool(_ActorTool):
    type: Literal["set_need"]
    bar_id: Id
    value: float


class RefillNeedsTool(_ActorTool):
    type: Literal["refill_needs"]
    actor_id: Id | None = Field(None, description="An NPC; default: every NPC.")


class TeleportTool(_Tool):
    type: Literal["teleport"]
    location_id: Id = Field(description="The player and the party here go there; no time.")


class TeleportThingTool(_Tool):
    type: Literal["teleport_thing"]
    thing_id: Id
    target: Holder = Field(description="A place, a character, a barter stock or a container.")


class TimeTool(_Tool):
    type: Literal["advance_time"]
    minutes: int = Field(gt=0, le=365 * 1440, description="Only forward (time is monotonic).")


class ImportItemTool(_ActorTool):
    type: Literal["import_item"]
    thing: Thing
    count: Count = 1


class SetLastSeenTool(_Tool):
    type: Literal["set_last_seen"]
    location_id: Id | None = Field(None, description="Default: everywhere but here.")
    minutes_ago: int = Field(ge=0, le=3650 * 1440)


class RespecSkillsTool(_ActorTool):
    type: Literal["respec_skills"]


class RespecAbilitiesTool(_ActorTool):
    type: Literal["respec_abilities"]
    from_level: Level = 1
    to_level: Level | None = Field(None, description="Default: the character's level.")


AdminTool = Annotated[
    AwardXpTool
    | HealTool
    | KillTool
    | IncapacitateTool
    | SetLevelTool
    | SetNeedTool
    | RefillNeedsTool
    | TeleportTool
    | TeleportThingTool
    | TimeTool
    | ImportItemTool
    | SetLastSeenTool
    | RespecSkillsTool
    | RespecAbilitiesTool,
    Field(discriminator="type"),
]


class ActorPatch(BaseModel):
    """FP-050: only the fields sent change. Inventory and position have their own routes;
    level and health the tools `set_level` and `heal`."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    aliases: list[Name] | None = Field(None, max_length=10)
    description: Text | None = None
    short_description: Text | None = None
    class_name: Label | None = None
    race: Label | None = None
    gender: Label | None = None
    is_hostile: bool | None = None
    hidden_from_player: bool | None = None
    important: bool | None = None
    faction_id: Id | None = None
    currency: int | None = Field(None, ge=0)
    willing_to_trade: bool | None = None
    need_bars: dict[Id, float] | None = None
    dispositions: dict[Id, dict[Id, int]] | None = None
    relationships: dict[Id, Text] | None = None
    important_memories: list[Text] | None = Field(None, max_length=100)
    personality: Personality | None = None


class AdminResult(BaseModel):
    scene: SceneView
    actor: Actor | None = Field(description="The character the tool changed, if any.")


class NpcInfo(BaseModel):
    """Legacy `/list_npcs` and `/locate`: where everyone really is (GM knowledge)."""

    id: Id
    name: str
    aliases: list[str]
    short_description: str
    location_id: Id | None
    is_dead: bool
    hidden_from_player: bool


class Export(BaseModel):
    """FP-166 (legacy `/export_history`, `/scene_summaries`)."""

    history: list[HistoryEntry]
    scenes: list[SceneSummary]


def _target(state: GameState, actor_id: str | None, *, npc: bool = False) -> Actor:
    found = state.actors.get(actor_id or state.player_id)
    if found is None:
        raise RuleViolation("unknown_reference", f"unknown actor {actor_id!r}")
    if npc and not found.is_npc:
        raise RuleViolation("not_an_npc", f"{found.id!r} is not an NPC")
    return found


def _progression_problems(
    state: GameState, npc: Actor, ask: "_Progression", plan: NpcProgression
) -> list[str]:
    per_level = Counter(a.level for a in plan.abilities)
    problems = [
        f"level {lvl}: {per_level[lvl]} abilities, need {ask.required}"
        for lvl in ask.levels
        if per_level[lvl] != ask.required
    ]
    problems += [
        f"ability {a.name!r}: level {a.level} is not one of {ask.levels}"
        for a in plan.abilities
        if a.level not in ask.levels
    ]
    names = [normalize(a.name) for a in npc.abilities] + [normalize(a.name) for a in plan.abilities]
    if len(set(names)) != len(names):
        problems.append("ability names must be new and unique")
    problems += [f"unknown attribute {k!r}" for k in plan.attributes if k not in npc.attributes]
    problems += [f"unknown skill {k!r}" for k in plan.skills if k not in state.skills]
    if sum(plan.attributes.values()) != ask.attribute_points:
        problems.append(f"spend exactly {ask.attribute_points} attribute points")
    if sum(plan.skills.values()) != ask.skill_points:
        problems.append(f"spend exactly {ask.skill_points} skill points")
    return problems


class _Progression(BaseModel):
    levels: list[int]  # levels that get abilities
    required: int
    attribute_points: int
    skill_points: int


def _commands(state: GameState, tool: AdminTool) -> list[Command]:
    match tool:
        case AwardXpTool(amount=amount):
            return [AwardXp(actor_id=_target(state, tool.actor_id).id, amount=amount, capped=False)]
        case HealTool():
            return [Revive(actor_id=_target(state, tool.actor_id).id)]
        case KillTool() | IncapacitateTool():
            outcome = "dead" if isinstance(tool, KillTool) else "incapacitated"
            return [
                SetCondition(actor_id=_target(state, tool.actor_id, npc=True).id, outcome=outcome)
            ]
        case SetLevelTool(level=level):
            return [SetLevel(actor_id=_target(state, tool.actor_id).id, level=level)]
        case SetNeedTool(bar_id=bar_id, value=value):
            return [SetNeed(actor_id=_target(state, tool.actor_id).id, bar_id=bar_id, value=value)]
        case RefillNeedsTool():
            bars = default_need_bars().bars
            npcs = (
                [_target(state, tool.actor_id, npc=True)]
                if tool.actor_id
                else [a for a in state.actors.values() if a.is_npc and not a.is_dead]
            )
            return [
                SetNeed(actor_id=a.id, bar_id=b, value=bars[b].max)
                for a in npcs
                for b in a.need_bars
                if b in bars
            ]
        case TeleportTool(location_id=location_id):
            player = state.actors[state.player_id]
            party = [
                m
                for m in player.party_member_ids
                if state.actors[m].location_id == player.location_id
            ]
            return [
                *(MoveActor(actor_id=a, location_id=location_id) for a in [player.id, *party]),
                VisitLocation(location_id=location_id, mode="teleport"),  # FAST-6
            ]
        case TeleportThingTool(thing_id=thing_id, target=target):  # FP-081, the whole stack
            if thing_id not in state.things:
                raise RuleViolation("unknown_reference", f"unknown thing {thing_id!r}")
            source = holder_of(state, thing_id)
            count = held(state, source)[thing_id]
            return [MoveThing(thing_id=thing_id, count=count, source=source, target=target)]
        case TimeTool(minutes=minutes):
            return [AdvanceTime(minutes=minutes)]
        case ImportItemTool(thing=thing, count=count):
            holder = Holder(kind="actor", id=_target(state, tool.actor_id).id)
            return [AddThing(thing=thing, count=count, holder=holder)]
        case SetLastSeenTool(location_id=where, minutes_ago=ago):
            here = state.actors[state.player_id].location_id
            seen = GameTime.from_total_minutes(max(0, state.time.total_minutes - ago))
            return [
                SetLastSeen(
                    actor_id=a.id,
                    sighting=Sighting(location_id=a.location_id, time=seen),
                )
                for a in state.actors.values()
                if a.is_npc
                and a.location_id is not None
                and (a.location_id == where if where else a.location_id != here)
            ]
        case RespecSkillsTool():
            return [ResetSkills(actor_id=_target(state, tool.actor_id).id)]
        case RespecAbilitiesTool(from_level=low, to_level=high):
            who = _target(state, tool.actor_id)
            return [ForgetAbilities(actor_id=who.id, from_level=low, to_level=high or who.level)]
    raise AssertionError(tool)


class GameMaster:
    def __init__(self, campaigns: CampaignService) -> None:
        self.campaigns = campaigns

    def rules(self, campaign_id: str) -> CampaignRules:
        return self.campaigns.rules_of(self.campaigns.state(campaign_id))

    async def set_rules(self, campaign_id: str, rules: CampaignRules) -> CampaignRules:
        """FP-105: the campaign keeps its own rules. Switching the game master mode is the
        user's own decision (local single user), so this needs no game master mode."""
        state = await self.campaigns._change(campaign_id, lambda _: [SetRules(rules=rules)])
        return self.campaigns.rules_of(state)

    async def run(self, campaign_id: str, tool: AdminTool) -> AdminResult:
        campaigns = self.campaigns
        async with campaigns.exclusive(campaign_id):
            campaign, state = campaigns.repo.load(campaign_id)
            require_game_master(campaigns.rules_of(state))
            if isinstance(tool, TeleportTool):
                if tool.location_id not in state.locations:
                    raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", "no such location")
                if state.locations[tool.location_id].is_stub:  # legacy expands it first
                    state = await campaigns.generation(state).expand(state, tool.location_id)
            try:
                commands = _commands(state, tool)
            except RuleViolation as exc:
                raise AppError(ErrorCode.INVALID_ACTION, 422, "Invalid action", str(exc)) from exc
            before = state
            state = campaigns.apply(state, commands)
            state = await self._npc_progression(state, before, tool)
            if isinstance(tool, TimeTool):  # the world catches up as after travel (FP-072)
                events = WorldEvents(campaigns.gateway(), campaigns.rules_of(state), campaigns.now)
                state, _ = await events.resolve_due(state)
            content = json.dumps(tool.model_dump(mode="json", exclude_none=True))
            note = history_command(
                state, role=Role.SYSTEM, kind="admin", content=content, created_at=campaigns.now()
            )
            state = campaigns.apply(state, [note])
            campaigns.repo.save(campaign_id, state, campaign.version)
        changed = None
        if isinstance(tool, _ActorTool) and not (
            isinstance(tool, RefillNeedsTool) and not tool.actor_id
        ):
            changed = state.actors[tool.actor_id or state.player_id]
        return AdminResult(scene=scene(state, campaigns.rules_of(state).character), actor=changed)

    async def _npc_progression(
        self, state: GameState, before: GameState, tool: AdminTool
    ) -> GameState:
        """B8-03 (PROG-9): an NPC that went up a level gets abilities for its new levels and
        spends its free points; without an answer the level stands, the points stay free.
        B8-04: an NPC skill respec spends the skill pool again; without an answer the tool
        fails and nothing changes (legacy restores the skills)."""
        npc_id = getattr(tool, "actor_id", None)
        npc = state.actors.get(npc_id or "")
        if npc is None or not npc.is_npc:
            return state
        rules = self.campaigns.rules_of(state)
        registry = SkillRegistry(skills=state.skills)
        pools = point_pools(npc, rules.character, registry)
        respec = isinstance(tool, RespecSkillsTool)
        old = before.actors[npc.id].level
        if not respec and npc.level <= old:
            return state
        required = rules.abilities_per_level
        ask = _Progression(
            levels=[] if respec else [n for n in missing_levels(npc, required) if n > old],
            required=required,
            attribute_points=0 if respec else attribute_growth(npc, rules.character, registry, old),
            skill_points=max(0, pools.skill_remaining),
        )

        def check(plan: NpcProgression) -> list[str]:
            return _progression_problems(state, npc, ask, plan)

        req = StructuredRequest(
            purpose="abilities",
            system=system_prompt(state.world, state.language),
            messages=[
                Message(
                    "user",
                    user_prompt(
                        "npc_progression",
                        state,
                        npc=npc,
                        skills=sorted(state.skills.values(), key=lambda s: s.id),
                        **ask.model_dump(),
                    ),
                )
            ],
            schema=NpcProgression,
            check=check,
        )
        try:
            plan = (await self.campaigns.gateway().complete_structured(req)).value
        except AIError as exc:
            if respec:
                raise
            log.info("npc_progression_skipped", extra={"code": exc.code})
            return state
        grant = GrantAbilities(
            actor_id=npc.id,
            abilities=[Ability(**a.model_dump()) for a in plan.abilities],
            required=required,
        )
        return self.campaigns.apply(
            state,
            [
                grant,
                RaiseAttributes(actor_id=npc.id, from_level=old, points=plan.attributes),
                *(
                    IncreaseSkill(actor_id=npc.id, skill_id=k, amount=v)
                    for k, v in plan.skills.items()
                ),
            ],
        )

    async def edit_npc(self, campaign_id: str, actor_id: str, patch: ActorPatch) -> Actor:
        """FP-050: validated like any change (references, invariants); need bars are clamped
        to their bounds and only stored bars can be set."""

        def commands(state: GameState) -> list[Command]:
            require_game_master(self.campaigns.rules_of(state))
            npc = state.actors.get(actor_id)
            if npc is None or not npc.is_npc:
                raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"no NPC {actor_id!r}")
            changes = patch.model_dump(exclude_unset=True)
            if "need_bars" in changes:
                bars = default_need_bars().bars
                unknown = set(changes["need_bars"]) - set(npc.need_bars)
                if unknown:
                    raise AppError(
                        ErrorCode.INVALID_ACTION,
                        422,
                        "Invalid action",
                        f"unknown need bars {sorted(unknown)}",
                    )
                changes["need_bars"] = {
                    k: min(bars[k].max, max(bars[k].min, v)) if k in bars else v
                    for k, v in changes["need_bars"].items()
                }
            if changes.get("hidden_from_player") and npc.is_dead:
                raise AppError(ErrorCode.INVALID_ACTION, 422, "Invalid action", "a corpse is seen")
            try:
                edited = Actor.model_validate(npc.model_dump() | changes)
            except ValidationError as exc:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR, 422, "Validation failed", str(exc)[:300]
                ) from exc
            return [UpdateActor(actor=edited)]

        state = await self.campaigns._change(campaign_id, commands)
        return state.actors[actor_id]

    async def edit_quest(self, campaign_id: str, quest_id: str, quest: Quest) -> Quest:
        """FP-143 (legacy quest editor): the quest as a whole, secret notes and rewards too, so
        only in game master mode; replaced atomically and checked like every change."""

        def commands(state: GameState) -> list[Command]:
            require_game_master(self.campaigns.rules_of(state))
            if quest_id not in state.quests:
                raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"no quest {quest_id!r}")
            if quest.id != quest_id:
                raise AppError(ErrorCode.VALIDATION_ERROR, 422, "Validation failed", "id mismatch")
            return [RemoveQuest(quest_id=quest_id), AddQuest(quest=quest)]

        state = await self.campaigns._change(campaign_id, commands)
        return state.quests[quest_id]

    def npcs(self, campaign_id: str) -> list[NpcInfo]:
        state = self.campaigns.state(campaign_id)
        require_game_master(self.campaigns.rules_of(state))
        return [
            NpcInfo(
                id=a.id,
                name=a.name,
                aliases=list(a.aliases),
                short_description=a.short_description,
                location_id=a.location_id,
                is_dead=a.is_dead,
                hidden_from_player=a.hidden_from_player,
            )
            for a in state.actors.values()
            if a.is_npc
        ]


def export(state: GameState) -> Export:
    return Export(history=state.history, scenes=state.scenes)


def export_markdown(state: GameState) -> str:
    """The story as Markdown: summaries first, then the entries with text (no diagnostics)."""
    lines = [f"# {state.world.name}", ""]
    if state.scenes:
        lines += ["## Scenes", ""]
        lines += [f"{i}. {s.summary}" for i, s in enumerate(state.scenes, 1)]
        lines += [""]
    lines += ["## Story", ""]
    for h in state.history:
        if not h.content or h.kind == "admin":
            continue
        if h.role is Role.USER:
            lines += [*(f"> {line}" for line in h.content.splitlines()), ""]
        elif h.role is Role.ASSISTANT:
            lines += [h.content, ""]
        else:
            lines += [f"*{h.content}*", ""]
    return "\n".join(lines)
