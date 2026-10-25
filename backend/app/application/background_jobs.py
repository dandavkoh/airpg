"""Background jobs after a turn (architecture §10; FP-023, FP-079, FP-029, NF-14, TI-10).
Source: legacy scene summaries (`api.js:15454`, config `summaries`),
`/api/short-descriptions/process`, offscreen NPC activity (`api.js:30215`), NPC details after
`npc_appear` (B8-09).

They run after the turn's commit as their own task: load under the lock, ask without it, then
commit under the lock only if nothing was saved meanwhile (the player's next turn always wins;
a stale result is dropped and the job is due again). Calls go through the
background lane (purpose `background`): the budget refuses them when background prompts are
disabled or a foreground call is in flight, and at most `background_calls` run per turn.
Any AI error skips the job; the story is not affected.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel

from app.ai.budget import BACKGROUND
from app.ai.context import HIDDEN_KINDS, HISTORY_ENTRIES, system_prompt, user_prompt
from app.ai.gateway import AIError, Message, StructuredRequest
from app.ai.proposals import apply_all, apply_changes, detail_commands, history_command
from app.ai.schemas.background import (
    MysteryCleanup,
    NpcDetails,
    PlotPlan,
    ScenePlan,
    ShortDescriptions,
)
from app.ai.schemas.changes import ProposedChange
from app.ai.schemas.offscreen import OffscreenPlan
from app.core.errors import AppError
from app.domain import defs
from app.domain.characters.actor import Actor
from app.domain.commands import (
    AddSceneSummary,
    CheckOffscreen,
    Command,
    MarkMysteriesChecked,
    NoteMystery,
    OffscreenUpdate,
    SetPlot,
    SetShortDescription,
)
from app.domain.errors import RuleViolation
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry, Quote, Role, SceneSummary
from app.domain.story.plot import PlotNotes
from app.domain.world.living import plan
from app.domain.world.location import Location
from app.domain.world.time import MINUTES_PER_DAY

if TYPE_CHECKING:
    from app.application.campaign_service import CampaignService

log = logging.getLogger(__name__)

OFFSCREEN_CHECKPOINTS = (7 * 60, 19 * 60)  # legacy: 07:00 and 19:00
# What a character may change offscreen: its own surroundings, never the player's lot.
OFFSCREEN_CHANGES = {
    "item_appear",
    "pick_up",
    "drop",
    "transfer",
    "consume",
    "damage",
    "heal",
    "status_gained",
    "status_lost",
    "condition",
    "relationship",
    "schedule_event",
    "description",
    "npc_appear",
}

Job = Callable[[GameState], Awaitable[GameState | None]]


def tonal_axes() -> dict[str, str]:
    """Unified tonal scale axes (id -> title and framing) for the plot prompt."""
    raw = defs.load("unified_tonal_scale")
    assert isinstance(raw, dict)
    return {k: f"{v['title']}: {v['framing']}" for k, v in raw["axes"].items()}


def recent(state: GameState) -> list[HistoryEntry]:
    """The story the plot prompts read: the newest entries with text, no hidden ones."""
    entries = [h for h in state.history if h.content and h.kind not in HIDDEN_KINDS]
    return entries[-HISTORY_ENTRIES:]


def unsummarized(state: GameState) -> list[HistoryEntry]:
    entries = state.history
    if state.scenes:
        ids = [h.id for h in entries]
        end = state.scenes[-1].end_entry_id
        if end in ids:
            entries = entries[ids.index(end) + 1 :]
    return entries


def missing_short_descriptions(
    state: GameState, limit: int = 10
) -> list[tuple[str, Actor | Location | Thing]]:
    found: list[tuple[str, Actor | Location | Thing]] = []
    found += [
        ("location", loc)
        for loc in state.locations.values()
        if not loc.is_stub and not loc.short_description and loc.description
    ]
    found += [
        ("actor", a)
        for a in state.actors.values()
        if a.is_npc and not a.short_description and a.description
    ]
    found += [
        ("thing", t) for t in state.things.values() if not t.short_description and t.description
    ]
    return found[:limit]


def offscreen_due(state: GameState) -> bool:
    """A checkpoint (07:00, 19:00) passed since the last check; the first check only notes
    the time."""
    last, now = state.offscreen_checked, state.time.total_minutes
    if last is None:
        return False
    for day in range(last.day_index, state.time.day_index + 1):
        for minute in OFFSCREEN_CHECKPOINTS:
            if last.total_minutes < day * MINUTES_PER_DAY + minute <= now:
                return True
    return False


def offscreen_places(state: GameState, candidates: list[Actor]) -> list[Location]:
    """Where the candidates may head: their regions and one exit beyond. The prompt stays the
    same size however much of the world is explored."""
    regions = {state.locations[c.location_id].region_id for c in candidates if c.location_id}
    near = {i for i, loc in state.locations.items() if loc.region_id in regions}
    beyond = {e.to_location_id for e in state.exits.values() if e.from_location_id in near}
    beyond |= {
        e.from_location_id
        for e in state.exits.values()
        if e.bidirectional and e.to_location_id in near
    }
    return [
        state.locations[i]
        for i in sorted(near | beyond)
        if i in state.locations and not state.locations[i].is_stub
    ]


def _touches_player(
    state: GameState, change: ProposedChange, rules: CampaignRules, at: str
) -> bool:
    """Offscreen nothing may reach the player (health, inventory, effects): tried alone first."""
    trial = apply_changes(state, [change], rules, at=at).state
    if touches := trial.actors[state.player_id] != state.actors[state.player_id]:
        log.info("offscreen_change_rejected", extra={"code": "affects_player"})
    return touches


def apply_offscreen(
    state: GameState,
    answer: OffscreenPlan,
    allowed: set[str],
    rules: CampaignRules,
    created_at: datetime,
) -> GameState:
    """Each action on its own: changes validated at the character's place (same rules as the
    player's; the player is elsewhere, so nothing reaches them), then goals, errand and a
    history note. Bad parts are dropped."""
    allowed = set(allowed)
    for action in answer.actions:
        npc = state.actors.get(action.actor_id)
        if action.actor_id not in allowed or npc is None or npc.location_id is None:
            log.info("offscreen_action_dropped", extra={"actor_id": action.actor_id})
            continue
        allowed.discard(action.actor_id)
        changes = [
            c
            for c in action.changes
            if c.type in OFFSCREEN_CHANGES and not _touches_player(state, c, rules, npc.location_id)
        ]
        state = apply_changes(state, changes, rules, at=npc.location_id).state
        npc = state.actors[action.actor_id]
        errand = None
        if action.travel_to and action.travel_to in state.locations and npc.location_id:
            errand = plan(state, npc, action.travel_to, state.time, errand=True)
        update = OffscreenUpdate(
            actor_id=npc.id,
            goals=list(action.goals) if action.goals is not None else None,
            errand=errand,
        )
        note = history_command(
            state,
            role=Role.SYSTEM,
            kind="offscreen",
            content=action.summary,
            created_at=created_at,
            location_id=npc.location_id,
        )
        state = apply_all(state, [update, note], rules)
    return state


class BackgroundJobs:
    def __init__(self, campaigns: "CampaignService") -> None:
        self.campaigns = campaigns
        self.calls = 0  # AI calls of the current run
        self.turn = 0  # the campaign's last turn when the run started

    def rules(self, state: GameState) -> CampaignRules:
        return self.campaigns.rules_of(state)

    async def _ask[T: BaseModel](
        self, schema: type[T], task: str, state: GameState, **ctx: object
    ) -> T:
        req = StructuredRequest(
            purpose=BACKGROUND,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt(task, state, **ctx))],
            schema=schema,
        )
        answer = (await self.campaigns.gateway().complete_structured(req)).value
        self.calls += 1  # answered calls; a failure ends the run anyway
        return answer

    def _apply_each(self, state: GameState, commands: list[Command]) -> GameState:
        for command in commands:
            try:
                state = apply_all(state, [command], self.rules(state))
            except RuleViolation as exc:
                log.info("background_change_rejected", extra={"code": exc.code})
        return state

    async def offscreen(self, state: GameState) -> GameState | None:
        """NF-14 / FP-029: at 07:00 and 19:00 important characters away from the player act."""
        if state.offscreen_checked is None:
            return apply_all(state, [CheckOffscreen()], self.rules(state))  # no call: first note
        if not offscreen_due(state):
            return None
        here = state.actors[state.player_id].location_id
        candidates = sorted(
            (
                a
                for a in state.actors.values()
                if a.is_npc
                and a.important
                and not a.is_dead
                and not a.is_incapacitated
                and a.location_id not in (None, here)
            ),
            key=lambda a: (a.last_offscreen.total_minutes if a.last_offscreen else -1, a.id),
        )[: self.rules(state).offscreen_npcs]
        state = apply_all(state, [CheckOffscreen()], self.rules(state))
        if not candidates:
            return state
        answer = await self._ask(
            OffscreenPlan,
            "offscreen",
            state,
            candidates=candidates,
            places=offscreen_places(state, candidates),
            count=len(candidates),
        )
        return apply_offscreen(
            state, answer, {c.id for c in candidates}, self.rules(state), self.campaigns.now()
        )

    async def flesh_out(self, state: GameState) -> GameState | None:
        """B8-09: characters from `npc_appear` get full values, five at a time."""
        sketches = [a for _, a in sorted(state.actors.items()) if a.sketch and not a.is_dead][:5]
        if not sketches:
            return None
        answer = await self._ask(
            NpcDetails,
            "npc_details",
            state,
            npcs=sketches,
            abilities_per_level=self.rules(state).abilities_per_level,
        )
        asked = {a.id for a in sketches}
        return self._apply_each(state, detail_commands(state, answer, asked, self.rules(state)))

    async def summarize(self, state: GameState) -> GameState | None:
        """FP-023: the oldest `summary_batch` entries beyond the raw window become a scene."""
        pending = unsummarized(state)
        if len(pending) - HISTORY_ENTRIES < self.rules(state).summary_batch:
            return None
        chunk = pending[: self.rules(state).summary_batch]
        answer = await self._ask(
            ScenePlan,
            "scene_summary",
            state,
            entries=[h for h in chunk if h.content and h.kind not in HIDDEN_KINDS],
        )
        scene = SceneSummary(
            start_entry_id=chunk[0].id,
            end_entry_id=chunk[-1].id,
            summary=answer.summary,
            details=list(answer.details),
            quotes=[Quote(character=q.character, text=q.text) for q in answer.quotes],
        )
        return self._apply_each(state, [AddSceneSummary(scene=scene)])

    async def describe(self, state: GameState) -> GameState | None:
        """FP-079: missing short descriptions, ten at a time; only the asked ones count."""
        wanted = missing_short_descriptions(state)
        if not wanted:
            return None
        answer = await self._ask(ShortDescriptions, "short_descriptions", state, entities=wanted)
        asked = {(kind, e.id) for kind, e in wanted}
        commands: list[Command] = [
            SetShortDescription(kind=i.kind, id=i.id, text=i.short_description)
            for i in answer.items
            if (i.kind, i.id) in asked
        ]
        return self._apply_each(state, commands)

    async def plot(self, state: GameState) -> GameState | None:
        """FP-024: every `plot_interval` turns, notes for the narrator (summary, possible
        next beats, tone); off in RP mode (FP-167)."""
        rules = self.rules(state)
        if rules.rp_mode or self.turn - state.plot.turn < rules.plot_interval:
            return None
        scale = tonal_axes()
        answer = await self._ask(
            PlotPlan, "plot_analysis", state, entries=recent(state), axes=scale
        )
        tone = {k: v for k, v in answer.tone.items() if k in scale and 1 <= v <= 5}
        notes = PlotNotes(
            summary=answer.summary, upcoming=list(answer.upcoming), tone=tone, turn=self.turn
        )
        return self._apply_each(state, [SetPlot(plot=notes)])

    async def mysteries(self, state: GameState) -> GameState | None:
        """FP-093: every `mystery_cleanup_interval` turns, solved mysteries are resolved
        (legacy mystery box cleanup)."""
        rules = self.rules(state)
        open_boxes = [b for b in state.mystery_boxes.values() if not b.resolved]
        if self.turn - state.mysteries_checked < rules.mystery_cleanup_interval:
            return None
        state = apply_all(state, [MarkMysteriesChecked(turn=self.turn)], rules)
        if not open_boxes:
            return state
        answer = await self._ask(
            MysteryCleanup, "mystery_cleanup", state, boxes=open_boxes, entries=recent(state)
        )
        known = {b.id: b for b in open_boxes}
        commands: list[Command] = [
            NoteMystery(box_id=i, name=known[i].name, resolved=True)
            for i in dict.fromkeys(answer.resolved)
            if i in known
        ]
        return self._apply_each(state, commands)

    async def run(self, campaign_id: str) -> int:
        """Runs the jobs that are due; returns the number of AI calls made."""
        self.calls = 0
        try:
            async with self.campaigns.exclusive(campaign_id):  # a turn or move runs: skip
                campaign, state = self.campaigns.repo.load(campaign_id)
            original, self.turn = state, campaign.last_turn
            jobs: list[Job] = [
                self.offscreen,
                self.flesh_out,
                self.summarize,
                self.describe,
                self.plot,
                self.mysteries,
            ]
            for job in jobs:  # no lock while asking: the player may start the next turn
                if self.calls >= self.rules(state).background_calls:
                    break
                try:
                    state = await job(state) or state
                except AIError as exc:
                    log.info(
                        "background_job_skipped", extra={"job": job.__name__, "code": exc.code}
                    )
                    break  # disabled, busy foreground or provider trouble: next turn
            if state != original:
                async with self.campaigns.exclusive(campaign_id):
                    # anything saved meanwhile wins: an older version is a 409, nothing is saved
                    self.campaigns.repo.save(campaign_id, state, campaign.version)
        except AppError as exc:  # busy, stale (409) or campaign gone: next turn
            log.info("background_jobs_skipped", extra={"code": exc.code})
        return self.calls
