"""Scheduled and random events (FP-072, FP-018; architecture §10). Source: `api.js`
`processDueScheduledEvents`, `runScheduledEventResolutionPrompt`, `maybeTriggerRandomEvent`.

Both are optional steps after the player's action, inside the same turn transaction: one AI
call per event, its changes validated by `app/ai/proposals.py` at the event's location. A
budget or AI error leaves the event for later (logged); the turn itself still succeeds.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.ai.context import scene_prompt, system_prompt
from app.ai.gateway import AIError, AIGateway, Message, StructuredRequest, TextResult
from app.ai.proposals import (
    AppliedChange,
    RejectedChange,
    apply_all,
    apply_changes,
    history_command,
)
from app.ai.schemas.events import EventResolution, NarratedChanges
from app.domain.commands import Command, SettleScheduledEvent, UseRandomEventSeed
from app.domain.ids import Id
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import Role
from app.domain.story.random_events import Pool, pick
from app.domain.world.scheduled_events import EventStatus, ScheduledEvent

log = logging.getLogger(__name__)

SCHEDULED, RANDOM = "scheduled_event", "random_event"  # AI purposes


class EventRecord(BaseModel):
    """One event in the turn record."""

    kind: Literal["scheduled", "random"]
    event_id: Id | None = None
    seed: str | None = None
    outcome: Literal["resolved", "skipped", "failed", "postponed"]
    summary: str = ""
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []


OnCall = Callable[[str, TextResult, int], None]  # purpose, result, format attempts
Outcome = Literal["resolved", "skipped", "failed"]


def due_events(state: GameState) -> list[ScheduledEvent]:
    """Pending events whose time has come, in due order (TIME-4)."""
    now = state.time.total_minutes
    due = [
        e
        for e in state.scheduled_events.values()
        if e.status is EventStatus.PENDING and e.due.total_minutes <= now
    ]
    return sorted(due, key=lambda e: (e.due.total_minutes, e.id))


class WorldEvents:
    def __init__(
        self,
        gateway: AIGateway,
        rules: CampaignRules,
        now: Callable[[], datetime],
        *,
        turn_id: str | None = None,
        on_call: OnCall | None = None,
    ) -> None:
        self.gateway, self.rules, self.now = gateway, rules, now
        self.turn_id = turn_id  # budget slot of the turn, None outside a turn
        self.on_call = on_call  # (purpose, format attempts) for the turn record

    async def _ask[T: BaseModel](
        self, schema: type[T], purpose: str, task: str, state: GameState, at: str, **ctx: object
    ) -> T:
        req = StructuredRequest(
            purpose=purpose,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", scene_prompt(task, state, at, **ctx))],
            schema=schema,
            turn_id=self.turn_id,
        )
        result = await self.gateway.complete_structured(req)
        if self.on_call:
            self.on_call(purpose, result.result, result.format_attempts)
        return result.value

    def _settle(
        self,
        state: GameState,
        event: ScheduledEvent,
        outcome: Outcome,
        summary: str = "",
        player_prose: str = "",
    ) -> GameState:
        command = SettleScheduledEvent(
            event_id=event.id,
            outcome=outcome,
            summary=summary,
            player_prose=player_prose,
            max_failures=self.rules.max_event_failures,
        )
        return apply_all(state, [command], self.rules)

    async def resolve_due(self, state: GameState) -> tuple[GameState, list[EventRecord]]:
        """Resolves up to `max_event_resolutions` due events; the rest wait for the next
        advance. Returns the new state and what happened."""
        records: list[EventRecord] = []
        for event in due_events(state)[: self.rules.max_event_resolutions]:
            place = state.locations.get(event.location_id or "")
            if place is None or place.is_stub:  # nowhere left for it to happen
                state = self._settle(state, event, "skipped")
                records.append(EventRecord(kind="scheduled", event_id=event.id, outcome="skipped"))
                continue
            present = state.actors[state.player_id].location_id == place.id
            try:
                answer = await self._ask(
                    EventResolution,
                    SCHEDULED,
                    "scheduled_event",
                    state,
                    place.id,
                    event=event,
                    player_present=present,
                )
            except AIError as exc:
                log.warning(
                    "scheduled_event_postponed", extra={"event_id": event.id, "code": exc.code}
                )
                records.append(
                    EventRecord(kind="scheduled", event_id=event.id, outcome="postponed")
                )
                break  # budget or provider trouble: later events wait as well
            state, record = self._resolution(state, event, answer, place.id, present)
            records.append(record)
        return state, records

    def _resolution(
        self,
        state: GameState,
        event: ScheduledEvent,
        answer: EventResolution,
        at: str,
        present: bool,
    ) -> tuple[GameState, EventRecord]:
        if not answer.happened:
            record = EventRecord(kind="scheduled", event_id=event.id, outcome="skipped")
            return self._settle(state, event, "skipped"), record
        result = apply_changes(state, answer.changes, self.rules, at=at)
        if result.rejected:  # EVENT-7: all or nothing, the event stays pending
            log.info("scheduled_event_failed", extra={"event_id": event.id})
            record = EventRecord(
                kind="scheduled",
                event_id=event.id,
                outcome="failed",
                summary=answer.summary,
                rejected=result.rejected,
            )
            return self._settle(state, event, "failed"), record
        summary = answer.summary or event.event
        prose = answer.prose_for_player.strip() if present else ""
        state = result.state
        commands: list[Command] = [
            history_command(
                state,
                role=Role.SYSTEM,
                kind="scheduled-event",
                content=summary,
                created_at=self.now(),
                location_id=at,
            )
        ]
        state = apply_all(state, commands, self.rules)
        if prose:
            visible = history_command(
                state,
                role=Role.ASSISTANT,
                kind="scheduled-event-prose",
                content=prose,
                created_at=self.now(),
                location_id=at,
            )
            state = apply_all(state, [visible], self.rules)
        state = self._settle(state, event, "resolved", summary=summary, player_prose=prose)
        record = EventRecord(
            kind="scheduled",
            event_id=event.id,
            outcome="resolved",
            summary=summary,
            applied=result.applied,
        )
        return state, record

    async def random_event(
        self, state: GameState, force: Pool | None = None
    ) -> tuple[GameState, EventRecord | None]:
        """Rolls for a random event at the player's location and narrates it (FP-018)."""
        player = state.actors[state.player_id]
        here = state.locations.get(player.location_id or "")
        if here is None:
            return state, None
        candidate = state.model_copy(deep=True)  # the roll advances the campaign RNG
        region = candidate.regions.get(here.region_id)
        party = [m for m in player.party_member_ids if candidate.actors[m].location_id == here.id]
        seed = pick(
            self.rules.random_events,
            candidate.rng,
            location_seeds=list(here.random_events),
            region_seeds=list(region.random_events) if region else [],
            has_party=bool(party),
            force=force,
        )
        if seed is None:
            return candidate, None
        try:
            answer = await self._ask(
                NarratedChanges,
                RANDOM,
                "random_event",
                candidate,
                here.id,
                seed=seed.text,
                writing_style_notes=candidate.world.writing_style_notes,
            )
        except AIError as exc:
            log.warning("random_event_skipped", extra={"code": exc.code})
            return candidate, None
        result = apply_changes(candidate, answer.changes, self.rules)
        candidate = result.state
        commands: list[Command] = []
        if seed.pool in (Pool.LOCATION, Pool.REGION):
            local = seed.pool is Pool.LOCATION
            commands.append(
                UseRandomEventSeed(
                    kind="location" if local else "region",
                    id=here.id if local else here.region_id,
                    seed=seed.text,
                )
            )
        candidate = apply_all(candidate, commands, self.rules)
        entry = history_command(
            candidate,
            role=Role.ASSISTANT,
            kind="random-event",
            content=answer.prose.strip(),
            created_at=self.now(),
        )
        candidate = apply_all(candidate, [entry], self.rules)
        record = EventRecord(
            kind="random",
            seed=seed.text,
            outcome="resolved",
            summary=answer.prose.strip()[:300],
            applied=result.applied,
            rejected=result.rejected,
        )
        return candidate, record
