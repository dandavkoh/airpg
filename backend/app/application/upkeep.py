"""Quest checks and housekeeping (FP-091, FP-014). Source: `Events.runQuestChecks`, config
`quest_checks.interval` (5), housekeeping prompt and `housekeeping.interval` (4).

Optional steps at the end of a turn, each one AI call every N turns, with the turn's budget.
Their answers are ordinary changes (objective completed, quest offer, tracker, relationship)
validated like the turn's own; an AI or budget error skips the step.
"""

import logging
from collections.abc import Callable

from pydantic import BaseModel

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIError, AIGateway, Message, StructuredRequest, TextResult
from app.ai.proposals import AppliedChange, RejectedChange, apply_changes
from app.ai.schemas.changes import ObjectiveCompleted, ProposedChange
from app.ai.schemas.upkeep import Housekeeping, QuestCheck
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry

log = logging.getLogger(__name__)

QUEST_CHECK, HOUSEKEEPING = "quest_check", "housekeeping"  # AI purposes
STORY_KINDS = {"player-input", "player-action", "npc-turn", "random-event", "scheduled-event-prose"}


class UpkeepRecord(BaseModel):
    purpose: str
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []


def recent_story(state: GameState, entries: int) -> list[HistoryEntry]:
    return [h for h in state.history[-entries:] if h.kind in STORY_KINDS and h.content]


class Upkeep:
    def __init__(
        self,
        gateway: AIGateway,
        rules: CampaignRules,
        *,
        turn_id: str | None,
        on_call: Callable[[str, TextResult, int], None] | None = None,
    ) -> None:
        self.gateway, self.rules = gateway, rules
        self.turn_id, self.on_call = turn_id, on_call

    async def _ask[T: BaseModel](
        self, schema: type[T], purpose: str, state: GameState, **ctx: object
    ) -> T | None:
        req = StructuredRequest(
            purpose=purpose,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt(purpose, state, **ctx))],
            schema=schema,
            turn_id=self.turn_id,
        )
        try:
            result = await self.gateway.complete_structured(req)
        except AIError as exc:
            log.warning("upkeep_skipped", extra={"purpose": purpose, "code": exc.code})
            return None
        if self.on_call:
            self.on_call(purpose, result.result, result.format_attempts)
        return result.value

    def _apply(
        self, state: GameState, purpose: str, changes: list[ProposedChange]
    ) -> tuple[GameState, UpkeepRecord]:
        result = apply_changes(state, changes, self.rules)
        return result.state, UpkeepRecord(
            purpose=purpose, applied=result.applied, rejected=result.rejected
        )

    async def quest_check(
        self, state: GameState, turn_number: int
    ) -> tuple[GameState, UpkeepRecord | None]:
        active = [q for q in state.quests.values() if not q.completed and not q.paused]
        if turn_number % self.rules.quest_check_interval or not active:
            return state, None
        answer = await self._ask(
            QuestCheck, QUEST_CHECK, state, quests=active, entries=recent_story(state, 12)
        )
        if answer is None:
            return state, None
        changes: list[ProposedChange] = [
            ObjectiveCompleted(type="objective_completed", quest_id=q.quest_id, objective_id=o)
            for q in answer.quests
            for o in dict.fromkeys(q.completed_objective_ids)
        ]
        return self._apply(state, QUEST_CHECK, changes)

    async def housekeeping(
        self, state: GameState, turn_number: int
    ) -> tuple[GameState, UpkeepRecord | None]:
        interval = self.rules.housekeeping_interval
        if turn_number % interval:
            return state, None
        answer = await self._ask(
            Housekeeping,
            HOUSEKEEPING,
            state,
            entries=recent_story(state, interval * 3),
            trackers=list(state.trackers.values()),
            max_trackers=self.rules.max_trackers,
        )
        if answer is None:
            return state, None
        return self._apply(state, HOUSEKEEPING, list(answer.changes))
