"""The turn pipeline (FP-001, FP-002, FP-003, FP-012, FP-013, FP-016, FP-090; architecture §7.4,
§9.3): interpret → roll → narrate → extract → validate → apply → commit.

A normal turn makes three AI calls; a rejected one makes one. The turn runs as a background
task under the campaign lock and reports progress as events; the stored turn record is the
truth (`GET …/turns/{id}`). Any failure before the commit leaves the campaign unchanged.
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai.context import disposition_types, need_triggers, system_prompt, user_prompt
from app.ai.gateway import (
    AIGateway,
    Message,
    StructuredRequest,
    StructuredResult,
    TextDelta,
    TextRequest,
    TextResult,
)
from app.ai.proposals import (
    AppliedChange,
    RejectedChange,
    appear_problems,
    apply_all,
    apply_changes,
    history_command,
)
from app.ai.schemas.changes import ChangeList, GameMasterAnswer, TimePassed
from app.ai.schemas.intent import Intent, SkillCheck
from app.application.background_jobs import BackgroundJobs
from app.application.campaign_service import (
    CampaignService,
    busy,
    pending_choice,
    require_game_master,
)
from app.application.combat_round import (
    InitiativeRecord,
    begin,
    end_commands,
    opportunity_attacks,
    rejoin,
    sprung_or_started,
)
from app.application.memories import Memories
from app.application.npc_turns import NpcTurnRecord, NpcTurns
from app.application.prose import deslop
from app.application.spellcasting import SpellCast, cast
from app.application.upkeep import Upkeep, UpkeepRecord
from app.application.world_events import EventRecord, WorldEvents
from app.core.errors import AppError, ErrorCode
from app.domain.characters.actor import Actor, check_side
from app.domain.characters.attributes import default_attributes
from app.domain.characters.skills import SkillRegistry
from app.domain.combat import AttackOutcome, can_act, hostile_here, is_hostile, resolve
from app.domain.commands import (
    CheckHidden,
    Command,
    CountDownCorpses,
    SetCombat,
    SetHidden,
    SetInitiative,
)
from app.domain.encounter import Combat, ReadiedAction
from app.domain.errors import RuleViolation
from app.domain.fields import LongText
from app.domain.hiding import contest, hidden_here
from app.domain.ids import Id
from app.domain.initiative import Turn, attack_edge, begin_player_turn, turns_until_player
from app.domain.naming import normalize
from app.domain.rules.checks import (
    CheckResult,
    Degree,
    Difficulty,
    Plausibility,
    automatic_degree,
    bounded_circumstance,
    resolve_check,
    resolve_opposed_check,
    success_steps,
)
from app.domain.state import GameState, actors_named
from app.domain.story.history import Role
from app.domain.story.mysteries import capacity_full
from app.domain.story.slop import Findings
from app.domain.world.routes import fast_travel_route

log = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15.0
KEEP_FINISHED = 100
# ponytail: a turn waiting for the player keeps the campaign lock; after this it fails
# (`input_timeout`) and nothing changes. Cancel (FP-017) ends it sooner.
INPUT_TIMEOUT_SECONDS = 15 * 60.0
PREFIXES = ("#", "?", "!!", "!", "@@@", "@@", "@")  # longest first
GM_PREFIXES = {"!", "!!", "@", "@@", "@@@"}
_ROLL_CONTROL = re.compile(r"<(-?\d+|f)>", re.IGNORECASE)


@dataclass(frozen=True)
class Action:
    """The player's text: prefix (FP-006..FP-010), body and inline roll controls (FP-005,
    legacy `extractInlineRollControls`: `<N>` sets the d20, `<f>` asks the player for it)."""

    prefix: str
    body: str
    die: int | None = None
    ask_roll: bool = False


def parse_action(text: str) -> Action:
    text = text.strip()
    prefix = next((p for p in PREFIXES if text.startswith(p)), "")
    body = text[len(prefix) :].strip()
    if prefix in ("#", "?"):
        return Action(prefix, body)
    dice = [m.group(1) for m in _ROLL_CONTROL.finditer(body)]
    numbers = [int(d) for d in dice if d.lower() != "f"]
    body = re.sub(r"[ \t]{2,}", " ", _ROLL_CONTROL.sub("", body)).strip()
    return Action(prefix, body, numbers[0] if numbers else None, len(numbers) < len(dice))


class TurnStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TurnRequest(BaseModel):
    client_turn_id: Id = Field(description="Chosen by the client; repeating it is idempotent.")
    text: LongText = Field(min_length=1, max_length=4000)


class AICall(BaseModel):
    purpose: str
    provider: str
    model: str
    latency_ms: int
    attempts: int = Field(description="Requests including repair retries.")


class Roll(BaseModel):
    reason: str
    skill: Id | None
    attribute: Id | None
    opponent_id: Id | None = None
    result: CheckResult


class TravelSuggestion(BaseModel):
    """The action sets out through this exit, or (`fast_travel`) to a visited place further
    away (REG-3, FAST-3/4). A successful action goes there within the turn, before the
    narration, with the party and these companions; a failed one stays put."""

    exit_id: Id | None
    destination_id: Id
    companion_ids: list[Id] = []
    fast_travel: bool = False
    travel_minutes: int = 0


class TurnError(BaseModel):
    code: str
    title: str


class AwaitingInput(BaseModel):
    """The turn waits for `POST …/turns/{id}/input` (architecture §9.3). No sentence of its
    own: the UI words the request in its language, `prompt` is the AI's text."""

    kind: Literal["roll", "question"]
    prompt: str = Field(description="`question`: the AI's question; `roll`: why the check.")
    subject: str | None = Field(
        default=None, description="`roll`: the skill or attribute rolled for; none when searching."
    )


class TurnInput(BaseModel):
    value: str = Field(min_length=1, max_length=2000, description="A d20 (1-20) or an answer.")


class TurnRecord(BaseModel):
    """The turn log entry (`turns/<id>.json`) and the API answer."""

    id: Id
    number: int
    text: str
    status: TurnStatus
    created_at: datetime
    finished_at: datetime | None = None
    intent: Intent | None = None
    rejected_reason: str | None = Field(None, description="Set when the action was rejected.")
    roll: Roll | None = None
    outcome: Degree | None = None
    narration: str = ""
    entry_id: Id | None = Field(None, description="History entry with the narration (since S50).")
    travel: TravelSuggestion | None = None
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []
    notes: list[str] = Field(default=[], description="Check details that were dropped.")
    events: list[EventRecord] = Field(
        default=[], description="Scheduled and random events resolved after the action."
    )
    attacks: list[AttackOutcome] = Field(default=[], description="Attacks of the action.")
    spell: SpellCast | None = Field(None, description="The spell cast in the action.")
    slop: Findings | None = Field(None, description="Overused language found (FP-021).")
    upkeep: list[UpkeepRecord] = Field(default=[], description="Quest check, housekeeping.")
    npc_turns: NpcTurnRecord | None = Field(None, description="What the NPCs did afterwards.")
    initiative: InitiativeRecord | None = Field(
        None, description="A fight started in this turn: the initiative order (rules §14.1)."
    )
    outpaced: bool = Field(
        False,
        description="Faster enemies took their turns first; the action was not carried out "
        "and is the player's to make again.",
    )
    opportunity_attacks: list[AttackOutcome] = Field(
        default=[], description="Enemies striking the fleeing player (rules §14.1)."
    )
    readied: ReadiedAction | None = Field(
        None, description="The action the player readied for a trigger."
    )
    ai_calls: list[AICall] = []
    awaiting: AwaitingInput | None = Field(None, description="Set while the turn waits.")
    error: TurnError | None = None


@dataclass
class _Live:
    """Events of a running turn for SSE subscribers (architecture §9.3)."""

    record: TurnRecord
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    done: bool = False
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: "asyncio.Task[None] | None" = None
    waiting: "asyncio.Future[str] | None" = None

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        async with self.changed:
            self.events.append((event, data))
            self.changed.notify_all()


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _check_label(state: GameState, skill: str | None, attribute: str | None) -> str | None:
    """Display name of a check: the world's skill label, else the attribute's (as on the sheet)."""
    if skill:
        return state.skills[skill].label if skill in state.skills else skill
    if attribute:
        labels = default_attributes()
        return labels[attribute].label if attribute in labels else attribute
    return None


def _attribute(actor: Actor, name: str | None) -> str | None:
    if not name:
        return None
    return next((a for a in actor.attributes if normalize(a) == normalize(name)), None)


class TurnService:
    def __init__(
        self,
        campaigns: CampaignService,
        end_budget: Callable[[str], None] | None = None,
        *,
        background: bool = False,
        max_calls: int | None = None,
    ) -> None:
        self.campaigns = campaigns
        self.end_budget = end_budget  # Budget.end_turn
        self.max_calls = max_calls  # AI_MAX_CALLS_PER_TURN: rewrites only get what is left
        self.live: dict[tuple[str, str], _Live] = {}
        self.background = background  # AI_BACKGROUND_ENABLED: jobs after each turn
        self.jobs: set[asyncio.Task[int]] = set()

    # --- API ---------------------------------------------------------------------------

    async def start(self, campaign_id: str, request: TurnRequest) -> TurnRecord:
        """Starts the turn in the background (202) or returns the turn with this
        `client_turn_id` (idempotent; a different text for the same id is a conflict)."""
        turn_id = request.client_turn_id
        existing = self._find(campaign_id, turn_id)
        if existing is not None:
            if existing.text != request.text:
                raise AppError(
                    ErrorCode.CONFLICT, 409, "Conflict", f"turn {turn_id!r} has another text"
                )
            return existing
        campaign, current = self.campaigns.repo.load(campaign_id)
        if current.actors[current.player_id].is_dead:  # game over: restore a snapshot
            raise AppError(
                ErrorCode.INVALID_ACTION, 422, "Invalid action", "player_dead: the player is dead"
            )
        action, rules = parse_action(request.text), self.campaigns.rules_of(current)
        if action.prefix != "#":  # a comment is always allowed
            pending_choice(current, rules)
        if action.prefix in GM_PREFIXES or action.die is not None:
            require_game_master(rules)
        if action.die is not None and not 1 <= action.die <= 20:  # BUG-05
            raise AppError(
                ErrorCode.INVALID_ACTION, 422, "Invalid action", "die_out_of_range: <N> is 1-20"
            )
        lock = self.campaigns.locks.setdefault(campaign_id, asyncio.Lock())
        if lock.locked():
            raise busy()
        await lock.acquire()
        for job in self.jobs:  # the player first: a background result would be stale anyway
            if job.get_name() == f"background:{campaign_id}":
                job.cancel()
        try:
            record = TurnRecord(
                id=turn_id,
                number=campaign.last_turn + 1,
                text=request.text,
                status=TurnStatus.RUNNING,
                created_at=self.campaigns.now(),
            )
            self._write(campaign_id, record)
        except BaseException:
            lock.release()
            raise
        live = _Live(record)
        self.live[(campaign_id, turn_id)] = live
        live.task = asyncio.create_task(self._run(campaign_id, live, lock))
        return record

    async def answer(self, campaign_id: str, turn_id: str, value: str) -> TurnRecord:
        """The player's answer to `awaiting_input` (FP-005 `<f>`, FP-019)."""
        live = self.live.get((campaign_id, turn_id))
        awaiting = live.record.awaiting if live else None
        if live is None or live.waiting is None or awaiting is None or live.waiting.done():
            self.get(campaign_id, turn_id)  # 404 for an unknown turn
            raise AppError(ErrorCode.CONFLICT, 409, "Conflict", "the turn is not waiting")
        value = value.strip()
        if awaiting.kind == "roll" and not (value.isdigit() and 1 <= int(value) <= 20):
            raise AppError(
                ErrorCode.INVALID_ACTION, 422, "Invalid action", "die_out_of_range: a d20 is 1-20"
            )
        live.waiting.set_result(value)
        return live.record

    async def cancel(self, campaign_id: str, turn_id: str) -> TurnRecord:
        """FP-017: stops a running turn before its commit; nothing changes. Retrying is a new
        turn (new `client_turn_id`)."""
        live = self.live.get((campaign_id, turn_id))
        if live is None or live.done or live.task is None:
            self.get(campaign_id, turn_id)  # 404 for an unknown turn
            raise AppError(ErrorCode.CONFLICT, 409, "Conflict", "the turn is not running")
        live.task.cancel()
        await asyncio.wait([live.task])
        return live.record

    def get(self, campaign_id: str, turn_id: str) -> TurnRecord:
        found = self._find(campaign_id, turn_id)
        if found is None:
            raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"turn {turn_id!r}")
        return found

    def recent(self, campaign_id: str, limit: int) -> list[TurnRecord]:
        """The last `limit` completed turns, oldest first (FP-140: roll cards of older turns).
        ponytail: reads every turn file; keep an index when campaigns reach thousands of turns."""
        records = (
            TurnRecord.model_validate_json(d) for d in self.campaigns.repo.list_turns(campaign_id)
        )
        done = sorted(
            (r for r in records if r.status is TurnStatus.COMPLETED), key=lambda r: r.number
        )
        return done[-limit:]

    async def events(self, campaign_id: str, turn_id: str) -> AsyncIterator[str]:
        """Replays the turn's events, then follows it live; a finished turn yields its final
        event only. Heartbeat comments keep idle connections open."""
        live = self.live.get((campaign_id, turn_id))
        if live is None:
            record = self.get(campaign_id, turn_id)
            yield _sse(*self._final_event(record))
            return
        sent = 0
        while True:
            async with live.changed:
                if sent == len(live.events) and not live.done:
                    try:
                        await asyncio.wait_for(live.changed.wait(), HEARTBEAT_SECONDS)
                    except TimeoutError:
                        pass
                pending, finished = live.events[sent:], live.done
            if not pending and sent == len(live.events) and not finished:
                yield ": heartbeat\n\n"
                continue
            for event in pending:
                yield _sse(*event)
            sent += len(pending)
            if finished and sent == len(live.events):
                return

    # --- internals ---------------------------------------------------------------------

    def _find(self, campaign_id: str, turn_id: str) -> TurnRecord | None:
        live = self.live.get((campaign_id, turn_id))
        if live is not None:
            return live.record
        data = self.campaigns.repo.read_turn(campaign_id, turn_id)
        if data is None:
            return None
        record = TurnRecord.model_validate_json(data)
        if record.status is TurnStatus.RUNNING:  # the process ended while it ran
            error = TurnError(code="interrupted", title="The turn was interrupted")
            record = record.model_copy(update={"status": TurnStatus.FAILED, "error": error})
        return record

    def _write(self, campaign_id: str, record: TurnRecord) -> None:
        self.campaigns.repo.write_turn(campaign_id, record.id, record.model_dump_json().encode())

    @staticmethod
    def _final_event(record: TurnRecord) -> tuple[str, dict[str, Any]]:
        if record.status is TurnStatus.FAILED and record.error:
            return "turn_failed", record.error.model_dump()
        return "turn_completed", {"turn": record.model_dump(mode="json")}

    async def _run(self, campaign_id: str, live: _Live, lock: asyncio.Lock) -> None:
        budget_id = f"{campaign_id}:{live.record.id}"
        try:
            live.record = await self._pipeline(campaign_id, live, budget_id)
        except asyncio.CancelledError:  # FP-017 cancel or shutdown, before the commit
            error = TurnError(code="cancelled", title="The turn was cancelled")
            live.record = live.record.model_copy(
                update={"status": TurnStatus.FAILED, "error": error}
            )
            raise
        except AppError as exc:
            self._fail(live, exc)
        except Exception as exc:
            log.error("turn_failed", exc_info=exc, extra={"campaign_id": campaign_id})
            self._fail(live, AppError(ErrorCode.INTERNAL_ERROR, 500, "Internal Server Error"))
        finally:
            if self.end_budget:
                self.end_budget(budget_id)
            live.record = live.record.model_copy(update={"finished_at": self.campaigns.now()})
            try:
                self._write(campaign_id, live.record)
            finally:
                lock.release()
                if self.background and live.record.status is TurnStatus.COMPLETED:
                    job = asyncio.create_task(
                        BackgroundJobs(self.campaigns).run(campaign_id),
                        name=f"background:{campaign_id}",
                    )
                    self.jobs.add(job)  # keep a reference until it is done
                    job.add_done_callback(self.jobs.discard)
                async with live.changed:
                    live.events.append(self._final_event(live.record))
                    live.done = True
                    live.changed.notify_all()
                # ponytail: finished turns keep their events in memory for late subscribers,
                # the oldest beyond KEEP_FINISHED are dropped (the record stays on disk).
                finished = [k for k, v in self.live.items() if v.done]
                for key in finished[: max(0, len(finished) - KEEP_FINISHED)]:
                    del self.live[key]

    def _fail(self, live: _Live, exc: AppError) -> None:
        log.warning("turn_failed", extra={"code": exc.code, "turn_id": live.record.id})
        error = TurnError(code=exc.code, title=exc.title)
        live.record = live.record.model_copy(update={"status": TurnStatus.FAILED, "error": error})

    async def _structured[T: BaseModel](
        self,
        gateway: AIGateway,
        schema: type[T],
        purpose: str,
        prompt: str,
        state: GameState,
        budget_id: str,
        calls: list[AICall],
        check: Callable[[T], list[str]] | None = None,
    ) -> T:
        req = StructuredRequest(
            purpose=purpose,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", prompt)],
            schema=schema,
            turn_id=budget_id,
            check=check,
            soft_check=True,
        )
        result: StructuredResult[T] = await gateway.complete_structured(req)
        calls.append(_call(purpose, result.result, result.format_attempts))
        return result.value

    async def _pipeline(self, campaign_id: str, live: _Live, budget_id: str) -> TurnRecord:
        record = live.record
        gateway = self.campaigns.gateway()
        campaign, state = self.campaigns.repo.load(campaign_id)
        rules = self.campaigns.rules_of(state)
        player = state.actors[state.player_id]
        here = state.locations[player.location_id or ""]
        seen = [a.id for a in state.actors.values() if a.location_id == here.id]  # HIDE-1/7
        present = [
            a.name
            for a in state.actors.values()
            if a.location_id == here.id and a.id != player.id and not a.hidden_from_player
        ]
        calls: list[AICall] = []
        action = parse_action(record.text)
        prefix = action.prefix
        if prefix == "#":  # FP-006: a comment, no AI call
            return self._aside(campaign_id, state, campaign.version, record, "comment", None, calls)
        if prefix == "?":  # FP-009: a question to the narrator, the story does not move
            answer = await self._ask_narrator(gateway, state, record, budget_id, calls)
            return self._aside(
                campaign_id, state, campaign.version, record, "question", answer, calls
            )
        if prefix == "!!":  # FP-008: the text itself is the event, no prose
            return await self._forced(campaign_id, live, state, campaign.version, action, calls)
        if prefix.startswith("@"):  # FP-010: a game master instruction
            return await self._generic(campaign_id, live, state, campaign.version, action, calls)
        creative = prefix == "!"  # FP-007: authoritative, no plausibility and no check
        text = record.text if not (action.die or action.ask_roll) else action.body

        def interpret(text: str) -> Awaitable[Intent]:
            prompt = user_prompt(
                "intent",
                state,
                character_name=player.name,
                present=present,
                action=text,
                currency=f"{player.currency} {state.world.currency_name_plural}".strip(),
                skills=[s.label for s in state.skills.values()],
                spells=[s.name for s in player.spells],
            )
            return self._structured(gateway, Intent, "intent", prompt, state, budget_id, calls)

        await live.emit("status", {"phase": "interpreting"})
        if creative or rules.rp_mode:  # FP-167: RP mode skips the plausibility check
            why = "Creative mode." if creative else "RP mode."
            intent = Intent(reason=why, type="trivial", minutes=0)
        else:
            intent = await interpret(text)
            if intent.question and rules.ask_player:  # FP-019: once per turn
                answer = await self._wait(live, "question", intent.question)
                text = f"{text}\n(Asked {intent.question!r}, the player answered: {answer})"
                intent = (await interpret(text)).model_copy(update={"question": None})
        record = record.model_copy(update={"intent": intent, "ai_calls": calls})
        user_entry = history_command(
            state,
            role=Role.USER,
            kind="player-input",
            content=text,
            created_at=self.campaigns.now(),
        )

        if intent.type == "rejected":  # FP-002: nothing but the rejection is recorded
            state = self.campaigns.apply(state, [user_entry])
            reason = history_command(
                state,
                role=Role.SYSTEM,
                kind="plausibility",
                content=intent.reason,
                created_at=self.campaigns.now(),
            )
            state = self.campaigns.apply(state, [reason])
            self._commit(campaign_id, state, campaign.version, record.number)
            return record.model_copy(
                update={"status": TurnStatus.COMPLETED, "rejected_reason": intent.reason}
            )

        notes: list[str] = []
        scene_id = player.location_id or ""
        if state.combat is not None:  # rules §14.1: the player's turn
            turn_start = begin_player_turn(state, state.combat)
            state = self.campaigns.apply(state, [SetInitiative(combat=turn_start)])
        last_combat = state.combat
        intent, extra, readied = self._declare(state, intent, notes)
        state = self._ready(state, readied)
        initiative: InitiativeRecord | None = None
        unaware: set[str] = set()
        ahead: list[Turn] = []  # turns before the player's first one in a fight just started
        if not rules.rp_mode and state.combat is None and extra and not intent.attacks:
            # a companion's attack starts the fight; the order is rolled before the NPC turns
            state = self.campaigns.apply(state, [SetCombat(in_combat=True)])
        if not rules.rp_mode and state.combat is None and intent.attacks:
            state, initiative, ahead = await self._start_fight(live, state, intent, extra)
            last_combat = state.combat
            unaware = initiative.ambush.surprised if initiative.ambush else set()
            enemies_first = rules.combat_npc_turns.enabled and any(
                t.kind == "act" and is_hostile(state, state.actors[t.actor_id]) for t in ahead
            )
            if enemies_first:  # faster enemies first, the action waits
                return await self._outpaced(
                    campaign_id,
                    live,
                    state,
                    campaign.version,
                    record,
                    text,
                    initiative,
                    ahead,
                    seen,
                )
        searching = intent.search and bool(hidden_here(state))
        travel = _travel(state, player, intent, notes)
        state, spell = self._cast(state, intent, notes)
        if spell is not None and not spell.cast:  # FP-182: no spell without the mana
            intent = intent.model_copy(update={"check": None, "attacks": []})
        roll: Roll | None = None
        if spell is not None and not spell.cast:
            outcome = Degree.IMPLAUSIBLE_FAILURE
        elif intent.check is not None or searching:
            await live.emit("status", {"phase": "rolling"})
            die = action.die
            if action.ask_roll:  # FP-005 `<f>`: the player's own d20
                what = (intent.check.skill or intent.check.attribute) if intent.check else None
                why = intent.check.reason if intent.check else intent.reason
                die = int(await self._wait(live, "roll", why, what))
            if searching:  # FP-052 (HIDE-2/3): against each hidden character here
                state, roll = self._search(state, intent.reason, die)
            else:
                assert intent.check is not None
                roll = self._roll(state, player, intent.check, notes, die)
            await live.emit("roll", self._roll_event(state, player, roll, hidden=searching))
            outcome = roll.result.degree
        else:
            outcome = automatic_degree(Plausibility(intent.type)) or Degree.AUTOMATIC_SUCCESS

        state, attacks = self._attacks(state, intent, notes, unaware)
        await self._emit_attacks(live, attacks)

        opportunity: list[AttackOutcome] = []
        if travel is not None and outcome.success and state.combat is not None:
            if intent.disengage:  # D&D Disengage: away without openings
                notes.append("disengaged: no opportunity attacks")
            else:
                state, opportunity = opportunity_attacks(state, rules, scene_id, notes)
                await self._emit_attacks(live, opportunity)
            if not can_act(state.actors[state.player_id]):
                notes.append("struck down while leaving the fight")
                travel = None
        in_fight = state.combat is not None  # rounds pass as time when the fight ends
        if travel is not None and outcome.success:
            state = await self._set_out(state, travel, notes)
            player = state.actors[state.player_id]
        await live.emit("status", {"phase": "narrating"})
        narration_req = TextRequest(
            purpose="narration",
            system=system_prompt(state.world, state.language),
            messages=[
                Message(
                    "user",
                    user_prompt(
                        "narration",
                        state,
                        character_name=player.name,
                        action=text,
                        outcome=outcome.value,
                        writing_style_notes=state.world.writing_style_notes,
                        attacks=attacks,
                        actors=state.actors,
                        spell=spell,
                        creative=creative,
                        mystery_capacity_full=capacity_full(
                            state, rules.max_mystery_threads, rules.max_open_mysteries
                        ),
                    ),
                )
            ],
            turn_id=budget_id,
        )
        narration = ""
        async for item in gateway.stream_text(narration_req):
            if isinstance(item, TextDelta):
                narration += item.text
                await live.emit("narration_delta", {"text": item.text})
            else:
                narration = item.text
                calls.append(_call("narration", item, 1))
        narration = original = narration.strip()  # the player read the original live
        narration, slop = await deslop(
            gateway,
            state,
            narration,
            rules,
            attempts=self._spare(state, len(calls)),
            turn_id=budget_id,
            on_call=lambda p, r, n: calls.append(_call(p, r, n)),
        )

        await live.emit("status", {"phase": "applying"})
        extracted = ChangeList()
        if not rules.rp_mode:  # FP-167: no event checks
            # facts from what was shown; the rewrite is wording only
            extracted = await self._extract(gateway, state, original, attacks, budget_id, calls)
        minutes = 0 if in_fight else intent.minutes
        changes = [*extracted.changes, TimePassed(type="time_passed", minutes=minutes)]
        applied = apply_changes(state, changes, rules)
        state = applied.state
        state = self.campaigns.apply(state, [user_entry])
        story = history_command(
            state,
            role=Role.ASSISTANT,
            kind="player-action",
            content=narration,
            created_at=self.campaigns.now(),
        )
        state = self.campaigns.apply(state, [story])

        def on_call(purpose: str, result: TextResult, attempts: int) -> None:
            calls.append(_call(purpose, result, attempts))

        await live.emit("status", {"phase": "npc_turns"})
        npcs = NpcTurns(gateway, rules, self.campaigns.now, turn_id=budget_id, on_call=on_call)
        acted = {a.attacker_id for a in attacks}
        npc_turns: NpcTurnRecord | None = None
        if not rules.rp_mode:  # FP-167: no NPC turns
            spot = state.actors[state.player_id].location_id or ""
            hiders, starts = sprung_or_started(state, spot)
            if starts:  # an ambush springs, or the story started the fight
                state, initiative = begin(state, rules, spot, extra=extra, hiders=hiders)
                await live.emit("initiative", initiative.model_dump(mode="json"))
            state = rejoin(state, rules, spot, extra)
            if state.combat is not None:
                # the action was the player's turn: the order runs on after the player.
                # ponytail: a fight started in the story starts at the player, so faster
                # enemies strike after the action in round 1; roll before the action (BL-66)
                combat, turns = turns_until_player(state, state.combat, from_start=False)
                state = self.campaigns.apply(state, [SetInitiative(combat=combat)])
                last_combat = state.combat
                if hostile_here(state, spot):
                    # faster companions (no faster enemy) act after the action, before the rest
                    state, npc_turns = await npcs.fight(state, [*ahead, *turns])
            else:
                state, npc_turns = await npcs.run(state, acted)
        if npc_turns:
            await self._emit_attacks(live, [*npc_turns.readied_attacks, *npc_turns.attacks])

        await live.emit("status", {"phase": "events"})
        world = WorldEvents(gateway, rules, self.campaigns.now, turn_id=budget_id, on_call=on_call)
        state, events = await world.resolve_due(state)
        state = await Memories(gateway, rules, turn_id=budget_id, on_call=on_call).party_interval(
            state, record.number
        )
        upkeep = Upkeep(gateway, rules, turn_id=budget_id, on_call=on_call)
        state, checked = await upkeep.quest_check(state, record.number)
        state, kept = await upkeep.housekeeping(state, record.number)
        if not rules.rp_mode:  # FP-167: no random events
            state, random_event = await world.random_event(state)
            events += [random_event] if random_event else []
        scene = state.actors[state.player_id].location_id
        if (  # an NPC turn outside the fight started one: its order begins with the player
            not rules.rp_mode
            and state.in_combat
            and state.combat is None
            and scene
            and hostile_here(state, scene)
        ):
            state, started = begin(state, rules, scene)
            initiative = initiative or started
            await live.emit("initiative", started.model_dump(mode="json"))
            last_combat = state.combat
        last_combat = state.combat or last_combat
        commands: list[Command] = [CheckHidden(seen_before=seen), CountDownCorpses()]
        commands += end_commands(state, rules, last_combat)  # nobody left to fight
        state = self.campaigns.apply(state, commands)
        state = await self._expand_scene(state)
        self._commit(campaign_id, state, campaign.version, record.number)
        return record.model_copy(
            update={
                "status": TurnStatus.COMPLETED,
                "roll": roll,
                "outcome": outcome,
                "narration": narration,
                "entry_id": story.entry.id,
                "travel": travel,
                "applied": applied.applied,
                "rejected": applied.rejected,
                "notes": notes,
                "events": events,
                "attacks": attacks,
                "spell": spell,
                "slop": slop,
                "upkeep": [u for u in (checked, kept) if u],
                "npc_turns": npc_turns,
                "initiative": initiative,
                "opportunity_attacks": opportunity,
                "readied": readied,
                "ai_calls": calls,
            }
        )

    async def _extract(
        self,
        gateway: AIGateway,
        state: GameState,
        narration: str,
        attacks: list[AttackOutcome],
        budget_id: str,
        calls: list[AICall],
    ) -> ChangeList:
        prompt = user_prompt(
            "extract_changes",
            state,
            narration=narration,
            attacks=attacks,
            actors=state.actors,
            disposition_types=disposition_types(),
            need_triggers=need_triggers(state.actors[state.player_id]),
        )
        return await self._structured(
            gateway,
            ChangeList,
            "extraction",
            prompt,
            state,
            budget_id,
            calls,
            check=lambda answer: appear_problems(state, answer.changes),
        )

    async def _wait(
        self,
        live: _Live,
        kind: Literal["roll", "question"],
        prompt: str,
        subject: str | None = None,
    ) -> str:
        """Pauses the turn for the player's input (`awaiting_input`, architecture §9.3)."""
        live.waiting = asyncio.get_running_loop().create_future()
        awaiting = AwaitingInput(kind=kind, prompt=prompt, subject=subject)
        live.record = live.record.model_copy(update={"awaiting": awaiting})
        await live.emit("awaiting_input", awaiting.model_dump())
        try:
            return await asyncio.wait_for(live.waiting, INPUT_TIMEOUT_SECONDS)
        except TimeoutError:
            raise AppError(
                ErrorCode.CONFLICT, 409, "No answer from the player", "input_timeout"
            ) from None
        finally:
            live.waiting = None
            live.record = live.record.model_copy(update={"awaiting": None})

    async def _forced(
        self,
        campaign_id: str,
        live: _Live,
        state: GameState,
        version: int,
        action: Action,
        calls: list[AICall],
    ) -> TurnRecord:
        """FP-008 (ALT-3): the text is read as what happened; no prose, NPC turns or random
        events, no time unless the changes say so."""
        record, budget_id = live.record, f"{campaign_id}:{live.record.id}"
        await live.emit("status", {"phase": "applying"})
        gateway = self.campaigns.gateway()
        extracted = await self._extract(gateway, state, action.body, [], budget_id, calls)
        applied = apply_changes(state, extracted.changes, self.campaigns.rules_of(state))
        entry = history_command(
            applied.state,
            role=Role.USER,
            kind="forced-event",
            content=record.text,
            created_at=self.campaigns.now(),
        )
        state = self.campaigns.apply(applied.state, [entry])
        state = await self._expand_scene(state)
        self._commit(campaign_id, state, version, record.number)
        return record.model_copy(
            update={
                "status": TurnStatus.COMPLETED,
                "applied": applied.applied,
                "rejected": applied.rejected,
                "ai_calls": calls,
            }
        )

    async def _generic(
        self,
        campaign_id: str,
        live: _Live,
        state: GameState,
        version: int,
        action: Action,
        calls: list[AICall],
    ) -> TurnRecord:
        """FP-010 (ALT-4..6): a game master instruction with validated changes. `@` is kept in
        the history, `@@` too but hidden from later prompts, `@@@` leaves no history entry."""
        record, budget_id = live.record, f"{campaign_id}:{live.record.id}"
        await live.emit("status", {"phase": "interpreting"})
        answer = await self._structured(
            self.campaigns.gateway(),
            GameMasterAnswer,
            "generic",
            user_prompt("generic_prompt", state, instruction=action.body),
            state,
            budget_id,
            calls,
            check=lambda answer: appear_problems(state, answer.changes),
        )
        applied = apply_changes(state, answer.changes, self.campaigns.rules_of(state))
        state = applied.state
        kinds = {"@": "generic", "@@": "gm"}.get(action.prefix)
        if kinds:
            for role, kind, content in (
                (Role.USER, f"{kinds}-prompt", record.text),
                (Role.ASSISTANT, f"{kinds}-answer", answer.reply),
            ):
                entry = history_command(
                    state, role=role, kind=kind, content=content, created_at=self.campaigns.now()
                )
                state = self.campaigns.apply(state, [entry])
        state = await self._expand_scene(state)
        self._commit(campaign_id, state, version, record.number)
        return record.model_copy(
            update={
                "status": TurnStatus.COMPLETED,
                "narration": answer.reply,
                "applied": applied.applied,
                "rejected": applied.rejected,
                "ai_calls": calls,
            }
        )

    async def _set_out(
        self, state: GameState, travel: TravelSuggestion, notes: list[str]
    ) -> GameState:
        """The narration then describes the place the player really reached."""
        try:
            return await self.campaigns.travel_within_turn(
                state, travel.destination_id, travel.travel_minutes, travel.companion_ids
            )
        except AppError as exc:  # dead, a pending choice, the place could not be generated
            notes.append(f"travel to {travel.destination_id!r} not possible: {exc.detail}")
            return state

    async def _expand_scene(self, state: GameState) -> GameState:
        """The story moved the player (`player_moved`) to a place not generated yet: it becomes
        a full place before the commit, like on a move (FP-062)."""
        here = state.actors[state.player_id].location_id
        if here is None or not state.locations[here].is_stub:
            return state
        return await self.campaigns.generation(state).expand(state, here)

    def _commit(self, campaign_id: str, state: GameState, version: int, number: int) -> None:
        """Autosave (FP-101: the state before this turn is kept as a rotating snapshot), then
        the atomic save with the version check."""
        self.campaigns.repo.snapshot(campaign_id, "autosave")
        self.campaigns.repo.save(campaign_id, state, version, last_turn=number)

    def _spare(self, state: GameState, used: int) -> int:
        """Rewrites are polish: they only get calls that the extraction and the NPC turns (plan
        and narration, e.g. enemies in combat) do not need."""
        rules = self.campaigns.rules_of(state)
        if self.max_calls is None:
            return rules.slop_attempts
        scene = state.actors[state.player_id].location_id
        fight = state.in_combat or (scene is not None and hostile_here(state, scene))
        npc = rules.combat_npc_turns if fight else rules.npc_turns  # combat may start this turn
        reserve = 1 + (2 if npc.enabled and npc.max_friendly + npc.max_hostile else 0)
        return max(0, min(rules.slop_attempts, self.max_calls - used - reserve))

    def _aside(
        self,
        campaign_id: str,
        state: GameState,
        version: int,
        record: TurnRecord,
        kind: str,
        answer: str | None,
        calls: list[AICall],
    ) -> TurnRecord:
        """Comment or question: only the history changes (no time, events or NPC turns)."""
        entry = history_command(
            state, role=Role.USER, kind=kind, content=record.text, created_at=self.campaigns.now()
        )
        state = self.campaigns.apply(state, [entry])
        if answer is not None:
            reply = history_command(
                state,
                role=Role.ASSISTANT,
                kind="question-answer",
                content=answer,
                created_at=self.campaigns.now(),
            )
            state = self.campaigns.apply(state, [reply])
        self._commit(campaign_id, state, version, record.number)
        return record.model_copy(
            update={"status": TurnStatus.COMPLETED, "narration": answer or "", "ai_calls": calls}
        )

    async def _ask_narrator(
        self,
        gateway: AIGateway,
        state: GameState,
        record: TurnRecord,
        budget_id: str,
        calls: list[AICall],
    ) -> str:
        req = TextRequest(
            purpose="narration",
            system=system_prompt(state.world, state.language),
            messages=[
                Message("user", user_prompt("question", state, question=record.text[1:].strip()))
            ],
            turn_id=budget_id,
        )
        result = await gateway.complete_text(req)
        calls.append(_call("narration", result, 1))
        return result.text.strip()

    def _cast(
        self, state: GameState, intent: Intent, notes: list[str]
    ) -> tuple[GameState, SpellCast | None]:
        if intent.spell is None:
            return state, None
        return cast(state, state.player_id, intent.spell, self.campaigns.rules_of(state), notes)

    def _attacks(
        self, state: GameState, intent: Intent, notes: list[str], unaware: set[str]
    ) -> tuple[GameState, list[AttackOutcome]]:
        """FP-095: the action's attacks, rolled with the campaign RNG; damage is applied at
        once and combat starts. An invalid attack is dropped with a note. Targets caught
        unaware by the player's ambush are struck with advantage (rules §14.1)."""
        scene = state.actors[state.player_id].location_id
        outcomes: list[AttackOutcome] = []
        if scene is None or not intent.attacks:
            return state, outcomes
        candidate, rules = state.model_copy(deep=True), self.campaigns.rules_of(state)
        for plan in intent.attacks:
            try:
                spec = plan.spec()
                edge = attack_edge(candidate, spec, unaware)
                rolled, commands = resolve(candidate, spec, rules, scene, edge)
                candidate = apply_all(candidate, [*commands, SetCombat(in_combat=True)], rules)
                outcomes += rolled
            except RuleViolation as exc:
                notes.append(f"attack by {plan.attacker_id!r} dropped: {exc}")
        return candidate, outcomes

    def _declare(
        self, state: GameState, intent: Intent, notes: list[str]
    ) -> tuple[Intent, list[Id], ReadiedAction | None]:
        """Rules §14.1: the player's attacks only (companions take their own turns, they and
        the targets join the fight); a disengaging player does not attack; a readied action
        holds the attacks until its trigger. Returns the intent, who joins, the readied action."""
        if self.campaigns.rules_of(state).rp_mode or not intent.attacks:
            return intent, [], None
        player = state.player_id
        own = [a for a in intent.attacks if a.attacker_id == player]
        others = [a for a in intent.attacks if a.attacker_id != player]
        notes += [f"{a.attacker_id!r} attacks on its own turn" for a in others]
        targets = [t.target_id for a in intent.attacks for t in a.targets]
        extra = list(dict.fromkeys([*(a.attacker_id for a in others), *targets]))
        readied: ReadiedAction | None = None
        if state.combat is not None and intent.disengage and own:
            notes.append("disengaging: no attack this turn")
            own = []
        elif state.combat is not None and intent.ready and own:
            readied = ReadiedAction(trigger=intent.ready, attacks=[a.spec() for a in own])
            own = []
        return intent.model_copy(update={"attacks": own}), extra, readied

    def _ready(self, state: GameState, readied: ReadiedAction | None) -> GameState:
        if readied is None or state.combat is None:
            return state
        held = state.combat.model_copy(update={"readied": readied})
        return self.campaigns.apply(state, [SetInitiative(combat=held)])

    async def _start_fight(
        self, live: _Live, state: GameState, intent: Intent, extra: list[Id]
    ) -> tuple[GameState, InitiativeRecord, list[Turn]]:
        """Rules §14.1: the player's attack starts a fight, so everyone rolls initiative first;
        an ambush (`intent.ambush`) pits the player's stealth against the enemies' passive
        perception. Returns the turns of those faster than the player."""
        rules = self.campaigns.rules_of(state)
        scene = state.actors[state.player_id].location_id or ""
        die = None
        if rules.combat.initiative.roll_own:  # the player throws the initiative d20
            die = int(await self._wait(live, "roll", intent.reason, "Initiative"))
        hiders = [state.player_id] if intent.ambush and not state.in_combat else []
        state, initiative = begin(
            state, rules, scene, extra=extra, hiders=hiders, by_player=True, player_die=die
        )
        await live.emit("initiative", initiative.model_dump(mode="json"))
        assert state.combat is not None
        combat, ahead = turns_until_player(state, state.combat, from_start=True)
        return self.campaigns.apply(state, [SetInitiative(combat=combat)]), initiative, ahead

    async def _outpaced(
        self,
        campaign_id: str,
        live: _Live,
        state: GameState,
        version: int,
        record: TurnRecord,
        text: str,
        initiative: InitiativeRecord,
        ahead: list[Turn],
        seen: list[Id],
    ) -> TurnRecord:
        """Rules §14.1: enemies with a higher initiative take their turns before the player's
        first action. The action is not carried out (no check, no time, no history entry);
        the client offers it again for the player's turn."""
        rules, budget_id = self.campaigns.rules_of(state), f"{campaign_id}:{record.id}"
        calls = record.ai_calls

        def on_call(purpose: str, result: TextResult, attempts: int) -> None:
            calls.append(_call(purpose, result, attempts))

        await live.emit("status", {"phase": "npc_turns"})
        npcs = NpcTurns(
            self.campaigns.gateway(), rules, self.campaigns.now, turn_id=budget_id, on_call=on_call
        )
        last: Combat | None = state.combat
        state, npc = await npcs.fight(state, ahead, waiting_action=text)
        if npc:
            await self._emit_attacks(live, [*npc.readied_attacks, *npc.attacks])
        commands: list[Command] = [CheckHidden(seen_before=seen), CountDownCorpses()]
        commands += end_commands(state, rules, state.combat or last)
        state = self.campaigns.apply(state, commands)
        self._commit(campaign_id, state, version, record.number)
        return record.model_copy(
            update={
                "status": TurnStatus.COMPLETED,
                "outpaced": True,
                "initiative": initiative,
                "npc_turns": npc,
                "ai_calls": calls,
            }
        )

    @staticmethod
    async def _emit_attacks(live: _Live, attacks: list[AttackOutcome]) -> None:
        for a in attacks:
            await live.emit(
                "attack",
                {
                    "attacker_id": a.attacker_id,
                    "target_id": a.target_id,
                    "die": a.result.die,
                    "dice": a.dice,
                    "edge": a.edge,
                    "total": a.result.hit_total,
                    "dc": a.result.hit_dc,
                    "hit": a.result.hit,
                    "damage": a.result.damage,
                    "defeated": a.result.defeated,
                },
            )

    def _search(self, state: GameState, reason: str, die: int | None) -> tuple[GameState, Roll]:
        """The player's perception against each hidden character here (one roll each, the
        first with `die`); success reveals. A failed search does not name anyone."""
        rules = self.campaigns.rules_of(state)
        candidate = state.model_copy(deep=True)
        found: list[tuple[str, CheckResult]] = []
        first: CheckResult | None = None
        for i, npc in enumerate(hidden_here(candidate)):
            result = contest(candidate, rules, npc, npc_hides=False, die=die if i == 0 else None)
            first = first or result
            if result.degree.success:
                found.append((npc.id, result))
        if found:
            reveal = [SetHidden(actor_id=npc_id, hidden=False) for npc_id, _ in found]
            candidate = apply_all(candidate, list(reveal), rules)
        assert first is not None
        opponent, result = found[0] if found else (None, first)
        skill = state.world.perception_skill or "perception"
        return candidate, Roll(
            reason=reason,
            skill=skill if skill in state.skills else None,
            attribute=state.world.perception_attribute or "wisdom",
            opponent_id=opponent,
            result=result,
        )

    def _roll_event(
        self, state: GameState, player: Actor, roll: Roll, *, hidden: bool
    ) -> dict[str, Any]:
        """The live `roll` event: the check by id and label, the parts of the total and the least
        total per success grade. A search goes against hidden characters, so it shows neither
        their total nor the steps (they would give it away)."""
        result = roll.result
        against = result.dc if result.dc is not None else result.opponent_total
        trivial = result.difficulty is Difficulty.TRIVIAL
        steps = []
        if against is not None and not hidden and not trivial:
            level = state.locations[player.location_id or ""].base_level
            rules = self.campaigns.rules_of(state).checks
            steps = success_steps(rules, against=against, level=level)
        return {
            "check": roll.skill or roll.attribute,
            "label": _check_label(state, roll.skill, roll.attribute),
            "die": result.die,
            "skill": result.skill,
            "attribute_bonus": result.attribute_bonus,
            "circumstance": result.circumstance,
            "total": result.total,
            "dc": result.dc,
            "opponent_total": None if hidden else result.opponent_total,
            "grades": [step.model_dump() for step in steps],
            "outcome": result.degree.value,
        }

    def _roll(
        self,
        state: GameState,
        player: Actor,
        check: SkillCheck,
        notes: list[str],
        die: int | None = None,
    ) -> Roll:
        """FP-003/FP-004 with the campaign RNG; the DC level is the location's level. Unknown
        skills count as missing (BUG-06); out-of-range circumstances are dropped (BUG-05)."""
        rules = self.campaigns.rules_of(state)
        level = state.locations[player.location_id or ""].base_level
        found = SkillRegistry(skills=state.skills).find(check.skill) if check.skill else None
        skill = found.id if found else None
        if check.skill and not found:
            notes.append(f"unknown skill {check.skill!r} counts as missing")
        attribute = _attribute(player, check.attribute)
        if check.attribute and not attribute:
            notes.append(f"unknown attribute {check.attribute!r} ignored")
        amounts = [m.amount for m in check.circumstance_modifiers]
        try:
            bounded_circumstance(
                amounts, rules.checks.max_circumstance_entry, rules.checks.max_circumstance_total
            )
        except RuleViolation as exc:
            notes.append(f"circumstance modifiers dropped: {exc}")
            amounts = []
        side = check_side(player, rules.character, skill=skill, attribute=attribute)
        opponent = None
        if check.opposed is not None:
            named = [
                a
                for a in actors_named(state, check.opposed.opponent, player.location_id)
                if a.id != player.id
            ]
            opponent = named[0] if len(named) == 1 else None
            if opponent is None:
                why = "is ambiguous here" if named else "is not here"
                notes.append(f"opponent {check.opposed.opponent!r} {why}; medium DC used")
        if opponent is not None:
            other = check_side(
                opponent,
                rules.character,
                skill=skill,
                attribute=_attribute(opponent, check.attribute),
            )
            result = resolve_opposed_check(
                rules.checks,
                state.rng,
                level=level,
                side=side,
                opponent=other,
                circumstances=amounts,
                die=die,
            )
        else:
            result = resolve_check(
                rules.checks,
                state.rng,
                level=level,
                difficulty=check.difficulty or Difficulty.MEDIUM,
                side=side,
                circumstances=amounts,
                die=die,
            )
        return Roll(
            reason=check.reason,
            skill=skill,
            attribute=attribute,
            opponent_id=opponent.id if opponent else None,
            result=result,
        )


def _travel(
    state: GameState, player: Actor, intent: Intent, notes: list[str]
) -> TravelSuggestion | None:
    """Resolves the intent's travel against the exits and the characters present."""
    if intent.travel is None:
        return None
    exit = next(
        (
            e
            for e in state.exits.values()
            if e.from_location_id == player.location_id
            and e.to_location_id == intent.travel.destination_id
        ),
        None,
    )
    route = None
    if exit is None:
        try:
            route = fast_travel_route(state, intent.travel.destination_id)
        except RuleViolation as exc:
            notes.append(f"travel destination {intent.travel.destination_id!r}: {exc}")
            return None
    companions: list[str] = []
    for name in intent.travel.companions:
        named = [
            a.id
            for a in actors_named(state, name, player.location_id)
            if a.is_npc and not a.is_dead
        ]
        found = named[0] if len(named) == 1 else None
        if found is None:
            notes.append(f"companion {name!r} {'is ambiguous' if named else 'is not here'}")
        elif found not in companions and found not in player.party_member_ids:
            companions.append(found)
    if route is not None:
        return TravelSuggestion(
            exit_id=None,
            destination_id=route.destination_id,
            companion_ids=companions,
            fast_travel=True,
            travel_minutes=route.travel_minutes,
        )
    assert exit is not None
    return TravelSuggestion(
        exit_id=exit.id,
        destination_id=exit.to_location_id,
        companion_ids=companions,
        travel_minutes=exit.travel_minutes,
    )


def _call(purpose: str, result: TextResult, attempts: int) -> AICall:
    return AICall(
        purpose=purpose,
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        attempts=attempts,
    )
