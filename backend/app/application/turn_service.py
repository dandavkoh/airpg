"""The turn pipeline (FP-001, FP-002, FP-003, FP-012, FP-013, FP-016, FP-090; architecture §7.4,
§9.3): interpret → roll → narrate → extract → validate → apply → commit.

A normal turn makes three AI calls; a rejected one makes one. The turn runs as a background
task under the campaign lock and reports progress as events; the stored turn record is the
truth (`GET …/turns/{id}`). Any failure before the commit leaves the campaign unchanged.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import (
    AICancelled,
    AIGateway,
    Message,
    StructuredRequest,
    StructuredResult,
    TextDelta,
    TextRequest,
    TextResult,
)
from app.ai.proposals import AppliedChange, RejectedChange, apply_changes, history_command
from app.ai.schemas.changes import ChangeList, TimePassed
from app.ai.schemas.intent import Intent, SkillCheck
from app.application.campaign_service import CampaignService, busy
from app.core.errors import AppError, ErrorCode
from app.domain.characters.actor import Actor, check_side
from app.domain.characters.skills import SkillRegistry
from app.domain.commands import CountDownCorpses
from app.domain.errors import RuleViolation
from app.domain.fields import LongText
from app.domain.ids import Id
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
)
from app.domain.state import GameState
from app.domain.story.history import Role

log = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15.0
KEEP_FINISHED = 100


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
    """The action sets out through this exit. The turn does not move anyone; the client
    confirms with `POST …/move` (`exit_id`, `companion_ids`), like legacy travel metadata."""

    exit_id: Id
    destination_id: Id
    companion_ids: list[Id] = []


class TurnError(BaseModel):
    code: str
    title: str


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
    travel: TravelSuggestion | None = None
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []
    notes: list[str] = Field(default=[], description="Check details that were dropped.")
    ai_calls: list[AICall] = []
    error: TurnError | None = None


@dataclass
class _Live:
    """Events of a running turn for SSE subscribers (architecture §9.3)."""

    record: TurnRecord
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    done: bool = False
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: "asyncio.Task[None] | None" = None

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        async with self.changed:
            self.events.append((event, data))
            self.changed.notify_all()


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _attribute(actor: Actor, name: str | None) -> str | None:
    if not name:
        return None
    return next((a for a in actor.attributes if normalize(a) == normalize(name)), None)


class TurnService:
    def __init__(
        self, campaigns: CampaignService, end_budget: Callable[[str], None] | None = None
    ) -> None:
        self.campaigns = campaigns
        self.end_budget = end_budget  # Budget.end_turn
        self.live: dict[tuple[str, str], _Live] = {}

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
        campaign = self.campaigns.get(campaign_id)
        lock = self.campaigns.locks.setdefault(campaign_id, asyncio.Lock())
        if lock.locked():
            raise busy()
        await lock.acquire()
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

    def get(self, campaign_id: str, turn_id: str) -> TurnRecord:
        found = self._find(campaign_id, turn_id)
        if found is None:
            raise AppError(ErrorCode.NOT_FOUND, 404, "Not found", f"turn {turn_id!r}")
        return found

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
        except asyncio.CancelledError:
            self._fail(live, AICancelled("turn cancelled"))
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
    ) -> T:
        req = StructuredRequest(
            purpose=purpose,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", prompt)],
            schema=schema,
            turn_id=budget_id,
        )
        result: StructuredResult[T] = await gateway.complete_structured(req)
        calls.append(_call(purpose, result.result, result.format_attempts))
        return result.value

    async def _pipeline(self, campaign_id: str, live: _Live, budget_id: str) -> TurnRecord:
        record = live.record
        gateway = self.campaigns.gateway()
        rules = self.campaigns.rules
        campaign, state = self.campaigns.repo.load(campaign_id)
        player = state.actors[state.player_id]
        here = state.locations[player.location_id or ""]
        present = [
            a.name
            for a in state.actors.values()
            if a.location_id == here.id and a.id != player.id and not a.hidden_from_player
        ]
        calls: list[AICall] = []

        await live.emit("status", {"phase": "interpreting"})
        intent = await self._structured(
            gateway,
            Intent,
            "intent",
            user_prompt(
                "intent",
                state,
                character_name=player.name,
                present=present,
                action=record.text,
                currency=f"{player.currency} {state.world.currency_name_plural}".strip(),
                skills=[s.label for s in state.skills.values()],
            ),
            state,
            budget_id,
            calls,
        )
        record = record.model_copy(update={"intent": intent, "ai_calls": calls})
        user_entry = history_command(
            state,
            role=Role.USER,
            kind="player-input",
            content=record.text,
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
        travel = _travel(state, player, intent, notes)
        roll: Roll | None = None
        if intent.check is not None:
            await live.emit("status", {"phase": "rolling"})
            roll = self._roll(state, player, intent.check, notes)
            result = roll.result
            await live.emit(
                "roll",
                {
                    "check": roll.skill or roll.attribute,
                    "die": result.die,
                    "total": result.total,
                    "dc": result.dc,
                    "outcome": result.degree.value,
                },
            )
            outcome = result.degree
        else:
            outcome = automatic_degree(Plausibility(intent.type)) or Degree.AUTOMATIC_SUCCESS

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
                        action=record.text,
                        outcome=outcome.value,
                        writing_style_notes=state.world.writing_style_notes,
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
        narration = narration.strip()

        await live.emit("status", {"phase": "applying"})
        extracted = await self._structured(
            gateway,
            ChangeList,
            "extraction",
            user_prompt("extract_changes", state, narration=narration),
            state,
            budget_id,
            calls,
        )
        changes = [*extracted.changes, TimePassed(type="time_passed", minutes=intent.minutes)]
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
        state = self.campaigns.apply(state, [story, CountDownCorpses()])
        self._commit(campaign_id, state, campaign.version, record.number)
        return record.model_copy(
            update={
                "status": TurnStatus.COMPLETED,
                "roll": roll,
                "outcome": outcome,
                "narration": narration,
                "travel": travel,
                "applied": applied.applied,
                "rejected": applied.rejected,
                "notes": notes,
                "ai_calls": calls,
            }
        )

    def _commit(self, campaign_id: str, state: GameState, version: int, number: int) -> None:
        """Autosave (FP-101: the state before this turn is kept as a rotating snapshot), then
        the atomic save with the version check."""
        self.campaigns.repo.snapshot(campaign_id, "autosave")
        self.campaigns.repo.save(campaign_id, state, version, last_turn=number)

    def _roll(self, state: GameState, player: Actor, check: SkillCheck, notes: list[str]) -> Roll:
        """FP-003/FP-004 with the campaign RNG; the DC level is the location's level. Unknown
        skills count as missing (BUG-06); out-of-range circumstances are dropped (BUG-05)."""
        rules = self.campaigns.rules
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
            opponent = next(
                (
                    a
                    for a in state.actors.values()
                    if a.location_id == player.location_id
                    and a.id != player.id
                    and normalize(check.opposed.opponent)
                    in {normalize(n) for n in [a.name, *a.aliases]}
                ),
                None,
            )
            if opponent is None:
                notes.append(f"opponent {check.opposed.opponent!r} is not here; medium DC used")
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
            )
        else:
            result = resolve_check(
                rules.checks,
                state.rng,
                level=level,
                difficulty=check.difficulty or Difficulty.MEDIUM,
                side=side,
                circumstances=amounts,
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
    if exit is None:
        notes.append(f"travel destination {intent.travel.destination_id!r} is not an exit here")
        return None
    companions: list[str] = []
    for name in intent.travel.companions:
        found = next(
            (
                a.id
                for a in state.actors.values()
                if a.is_npc
                and not a.is_dead
                and a.location_id == player.location_id
                and normalize(name) in {normalize(n) for n in [a.name, *a.aliases]}
            ),
            None,
        )
        if found is None:
            notes.append(f"companion {name!r} is not here")
        elif found not in companions and found not in player.party_member_ids:
            companions.append(found)
    return TravelSuggestion(
        exit_id=exit.id, destination_id=exit.to_location_id, companion_ids=companions
    )


def _call(purpose: str, result: TextResult, attempts: int) -> AICall:
    return AICall(
        purpose=purpose,
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
        attempts=attempts,
    )
