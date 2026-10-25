"""NPC turns after the player's action (FP-096, BUG-14). Source: `api.js` (~29995-30080)
`executeNpcTurnsAfterPlayer`, `runNextNpcListPrompt`, `pruneNpcNamesToDispositionLimits`.

In combat the combat rules apply (on by default), otherwise the normal ones (off by default).
Two AI calls: who acts and how (attacks are rolled by the rules), then prose with the changes
it describes. Nobody acts twice in a turn: attackers of the player's action are excluded
(COMBAT-1/2). An AI error skips the NPC turns; the player's turn still counts.
"""

import logging
from collections.abc import Callable, Collection
from datetime import datetime

from pydantic import BaseModel, Field

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIError, AIGateway, Message, StructuredRequest, TextResult
from app.ai.proposals import (
    AppliedChange,
    RejectedChange,
    apply_all,
    apply_changes,
    history_command,
)
from app.ai.schemas.combat import NpcAction, NpcTurnPlan
from app.ai.schemas.events import NarratedChanges
from app.application.spellcasting import SpellCast, cast
from app.domain.characters.actor import Actor
from app.domain.combat import AttackOutcome, can_act, is_hostile, resolve
from app.domain.commands import SetCombat
from app.domain.errors import RuleViolation
from app.domain.ids import Id
from app.domain.rules.campaign import CampaignRules, NpcTurnRules
from app.domain.state import GameState
from app.domain.story.history import Role

log = logging.getLogger(__name__)

PLAN, NARRATION = "npc_turns", "npc_narration"  # AI purposes


class NpcTurnRecord(BaseModel):
    actions: list[NpcAction] = []
    attacks: list[AttackOutcome] = []
    spells: dict[Id, SpellCast] = Field(default={}, description="Actor id -> its spell (FP-182).")
    prose: str = ""
    entry_id: str | None = Field(None, description="History entry with the prose (since S50).")
    applied: list[AppliedChange] = []
    rejected: list[RejectedChange] = []
    notes: list[str] = []


def eligible(state: GameState, scene: str, acted: Collection[str]) -> list[Actor]:
    return [
        a
        for a in state.actors.values()
        if a.is_npc
        and a.location_id == scene
        and can_act(a)
        and not a.hidden_from_player
        and a.id not in acted
    ]


def prune(
    state: GameState, actions: list[NpcAction], allowed: Collection[str], rules: NpcTurnRules
) -> tuple[list[NpcAction], list[str]]:
    """Known, present, able and not yet acted; each once; friendly and hostile limits."""
    kept: list[NpcAction] = []
    notes: list[str] = []
    counts = {True: 0, False: 0}
    for action in actions:
        if action.actor_id not in allowed or any(k.actor_id == action.actor_id for k in kept):
            notes.append(f"{action.actor_id!r} cannot act now")
            continue
        hostile = is_hostile(state, state.actors[action.actor_id])
        if counts[hostile] >= (rules.max_hostile if hostile else rules.max_friendly):
            notes.append(
                f"{action.actor_id!r} exceeds the {'hostile' if hostile else 'friendly'} limit"
            )
            continue
        if action.attack is not None and action.attack.attacker_id != action.actor_id:
            notes.append(f"{action.actor_id!r} cannot attack for someone else")
            action = action.model_copy(update={"attack": None})
        counts[hostile] += 1
        kept.append(action)
    return kept, notes


class NpcTurns:
    def __init__(
        self,
        gateway: AIGateway,
        rules: CampaignRules,
        now: Callable[[], datetime],
        *,
        turn_id: str | None,
        on_call: Callable[[str, TextResult, int], None] | None = None,
    ) -> None:
        self.gateway, self.rules, self.now = gateway, rules, now
        self.turn_id, self.on_call = turn_id, on_call

    async def _ask[T: BaseModel](
        self, schema: type[T], purpose: str, task: str, state: GameState, **ctx: object
    ) -> T:
        req = StructuredRequest(
            purpose=purpose,
            system=system_prompt(state.world, state.language),
            messages=[Message("user", user_prompt(task, state, **ctx))],
            schema=schema,
            turn_id=self.turn_id,
        )
        result = await self.gateway.complete_structured(req)
        if self.on_call:
            self.on_call(purpose, result.result, result.format_attempts)
        return result.value

    def _cast(
        self, state: GameState, action: NpcAction, record: NpcTurnRecord
    ) -> tuple[GameState, SpellCast | None]:
        if action.spell is None:
            return state, None
        notes: list[str] = []
        state, spell = cast(state, action.actor_id, action.spell, self.rules, notes)
        record.notes += [f"{action.actor_id!r}: {n}" for n in notes]
        if spell is not None:
            record.spells[action.actor_id] = spell
        return state, spell

    async def run(
        self, state: GameState, acted: Collection[Id]
    ) -> tuple[GameState, NpcTurnRecord | None]:
        scene = state.actors[state.player_id].location_id
        rules = self.rules.combat_npc_turns if state.in_combat else self.rules.npc_turns
        if scene is None or not rules.enabled or rules.max_friendly + rules.max_hostile == 0:
            return state, None
        candidate = state.model_copy(deep=True)
        if rules.frequency < 1 and candidate.rng.randint(1, 1000) > rules.frequency * 1000:
            return candidate, None
        actors = eligible(candidate, scene, acted)
        if not actors:
            return candidate, None
        try:
            plan = await self._ask(
                NpcTurnPlan,
                PLAN,
                "npc_turns",
                candidate,
                actors=actors,
                hostile=[a.id for a in actors if is_hostile(candidate, a)],
                in_combat=candidate.in_combat,
                max_friendly=rules.max_friendly,
                max_hostile=rules.max_hostile,
            )
            record = NpcTurnRecord()
            actions, record.notes = prune(
                candidate, list(plan.actions), {a.id for a in actors}, rules
            )
            if not actions:
                return candidate, record
            record.actions = actions
            for action in actions:
                candidate, spell = self._cast(candidate, action, record)
                if action.attack is None or (spell is not None and not spell.cast):
                    continue  # FP-182: no spell attack without the mana
                try:
                    outcomes, commands = resolve(candidate, action.attack.spec(), self.rules, scene)
                    candidate = apply_all(
                        candidate, [*commands, SetCombat(in_combat=True)], self.rules
                    )
                    record.attacks += outcomes
                except RuleViolation as exc:
                    record.notes.append(f"attack by {action.actor_id!r} dropped: {exc}")
            answer = await self._ask(
                NarratedChanges,
                NARRATION,
                "npc_narration",
                candidate,
                actions=actions,
                attacks=record.attacks,
                spells=record.spells,
                mana_bar=self.rules.spells.need_bar,
                actors=candidate.actors,
                writing_style_notes=candidate.world.writing_style_notes,
            )
        except AIError as exc:
            log.warning("npc_turns_skipped", extra={"code": exc.code})
            return state, None
        result = apply_changes(candidate, answer.changes, self.rules)
        record.applied, record.rejected = result.applied, result.rejected
        record.prose = answer.prose.strip()
        entry = history_command(
            result.state,
            role=Role.ASSISTANT,
            kind="npc-turn",
            content=record.prose,
            created_at=self.now(),
        )
        record.entry_id = entry.entry.id
        return apply_all(result.state, [entry], self.rules), record
