"""NPC turns after the player's action (FP-096, BUG-14). Source: `api.js` (~29995-30080)
`executeNpcTurnsAfterPlayer`, `runNextNpcListPrompt`, `pruneNpcNamesToDispositionLimits`.

In combat the combat rules apply (on by default), otherwise the normal ones (off by default).
Two AI calls: who acts and how (attacks are rolled by the rules), then prose with the changes
it describes.

Outside a fight (`run`) the model picks who acts; nobody acts twice in a turn, attackers of
the player's action are excluded (COMBAT-1/2), and an AI error skips the NPC turns.

In a fight (`fight`, docs/rules.md §14.1) the turns come in initiative order. One plan covers
them all; each turn resolves when it comes, so whoever falls before its turn does not act, an
attack on someone already down goes to a new target, and a readied action of the player goes
off just before the action that sets it off. A hostile character without a plan attacks by
the rules (the AI failed, ran out of budget or left it out); without prose the results stand.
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
from app.domain.commands import SetCombat, SetInitiative
from app.domain.encounter import AttackSpec
from app.domain.errors import RuleViolation
from app.domain.ids import Id
from app.domain.initiative import (
    Turn,
    attack_edge,
    default_attack,
    player_side,
    retarget,
    use_reaction,
)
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
    turns: list[Turn] = Field(
        default=[], description="In a fight: every turn in initiative order (rules §14.1)."
    )
    rule_attacks: list[Id] = Field(
        default=[], description="Who attacked by the rules because no plan named them."
    )
    readied_attacks: list[AttackOutcome] = Field(
        default=[], description="The player's readied attacks that went off."
    )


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


def within_limits(state: GameState, turns: list[Turn], rules: NpcTurnRules) -> list[Id]:
    """The characters who act, in order: the first `max_hostile` enemies and `max_friendly`
    others (the rest wait this time)."""
    side = player_side(state)
    hostile = [t.actor_id for t in turns if t.kind == "act" and t.actor_id not in side]
    friendly = [t.actor_id for t in turns if t.kind == "act" and t.actor_id in side]
    chosen = {
        *list(dict.fromkeys(hostile))[: rules.max_hostile],
        *list(dict.fromkeys(friendly))[: rules.max_friendly],
    }
    return [i for i in dict.fromkeys(t.actor_id for t in turns) if i in chosen]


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

    def _strike(
        self, state: GameState, spec: AttackSpec, scene: str, record: NpcTurnRecord
    ) -> tuple[GameState, list[AttackOutcome]]:
        try:
            outcomes, commands = resolve(state, spec, self.rules, scene, attack_edge(state, spec))
            return apply_all(state, [*commands, SetCombat(in_combat=True)], self.rules), outcomes
        except RuleViolation as exc:
            record.notes.append(f"attack by {spec.attacker_id!r} dropped: {exc}")
            return state, []

    def _record_prose(
        self, state: GameState, record: NpcTurnRecord, answer: NarratedChanges | None
    ) -> GameState:
        if answer is None:
            return state
        result = apply_changes(state, answer.changes, self.rules)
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
        return apply_all(result.state, [entry], self.rules)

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
                candidate, outcomes = self._strike(candidate, action.attack.spec(), scene, record)
                record.attacks += outcomes
            answer = await self._narrate(candidate, record, actions)
        except AIError as exc:
            log.warning("npc_turns_skipped", extra={"code": exc.code})
            return state, None
        return self._record_prose(candidate, record, answer), record

    async def _narrate(
        self,
        state: GameState,
        record: NpcTurnRecord,
        actions: list[NpcAction],
        **ctx: object,
    ) -> NarratedChanges:
        return await self._ask(
            NarratedChanges,
            NARRATION,
            "npc_narration",
            state,
            actions=actions,
            attacks=record.attacks,
            spells=record.spells,
            mana_bar=self.rules.spells.need_bar,
            actors=state.actors,
            writing_style_notes=state.world.writing_style_notes,
            **ctx,
        )

    async def fight(
        self, state: GameState, turns: list[Turn], *, waiting_action: str | None = None
    ) -> tuple[GameState, NpcTurnRecord | None]:
        """The turns of one stretch between two player inputs (`npc_turns`), in order.
        `waiting_action`: the player's action that faster enemies get ahead of."""
        scene = state.actors[state.player_id].location_id
        rules = self.rules.combat_npc_turns
        if scene is None or state.combat is None or not rules.enabled or not turns:
            return state, None
        record = NpcTurnRecord(turns=turns)
        acting = within_limits(state, turns, rules)
        if not acting:
            return state, record
        candidate = state.model_copy(deep=True)
        actors = [candidate.actors[i] for i in acting]
        readied = candidate.combat.readied if candidate.combat else None
        try:
            plan: NpcTurnPlan | None = await self._ask(
                NpcTurnPlan,
                PLAN,
                "npc_turns",
                candidate,
                actors=actors,
                turns=[t for t in turns if t.actor_id in acting],
                hostile=[a.id for a in actors if is_hostile(candidate, a)],
                in_combat=True,
                readied=readied,
                waiting_action=waiting_action,
                max_friendly=rules.max_friendly,
                max_hostile=rules.max_hostile,
            )
        except AIError as exc:  # the rules still play the enemies' turns
            log.warning("npc_plan_skipped", extra={"code": exc.code})
            record.notes.append(f"no plan ({exc.code}): enemies attack by the rules")
            plan = None
        actions, notes = prune(candidate, list(plan.actions) if plan else [], acting, rules)
        record.actions, record.notes = actions, [*record.notes, *notes]
        planned = {a.actor_id: a for a in actions}
        trigger = plan.readied_trigger if plan and readied else None
        for turn in (t for t in turns if t.kind == "act" and t.actor_id in acting):
            if not can_act(candidate.actors[turn.actor_id]):
                record.notes.append(f"{turn.actor_id!r} fell before its turn")
                continue
            if turn.actor_id == trigger:
                candidate = self._readied(candidate, scene, record)
                trigger = None
                if not can_act(candidate.actors[turn.actor_id]):
                    continue
            candidate = self._take_turn(candidate, turn, planned.get(turn.actor_id), scene, record)
        try:
            answer: NarratedChanges | None = await self._narrate(
                candidate,
                record,
                actions,
                turns=turns,
                waiting_action=waiting_action,
                readied_attacks=record.readied_attacks,
            )
        except AIError as exc:  # documented degradation: the rolled results stand
            log.warning("npc_narration_skipped", extra={"code": exc.code})
            answer = None
        return self._record_prose(candidate, record, answer), record

    def _take_turn(
        self,
        state: GameState,
        turn: Turn,
        action: NpcAction | None,
        scene: str,
        record: NpcTurnRecord,
    ) -> GameState:
        combat = state.combat
        assert combat is not None
        spec: AttackSpec | None = None
        if action is not None:
            if not turn.repeat:
                state, spell = self._cast(state, action, record)
                if spell is not None and not spell.cast:
                    return state  # FP-182: no spell attack without the mana
            spec = action.attack.spec() if action.attack else None
        elif is_hostile(state, state.actors[turn.actor_id]):
            spec = default_attack(state, combat, turn.actor_id)
            record.rule_attacks += [turn.actor_id] if spec else []
        if spec is None:
            return state
        aimed = retarget(state, combat, spec)
        if aimed is None:
            record.notes.append(f"{turn.actor_id!r} finds no one to attack")
            return state
        state, outcomes = self._strike(state, aimed, scene, record)
        record.attacks += outcomes
        return state

    def _readied(self, state: GameState, scene: str, record: NpcTurnRecord) -> GameState:
        """The player's readied attacks go off now, with the player's reaction."""
        combat = state.combat
        player = state.actors[state.player_id]
        if combat is None or combat.readied is None or not can_act(player):
            return state
        held = combat.readied
        state = apply_all(
            state,
            [
                SetInitiative(
                    combat=use_reaction(combat, player.id).model_copy(update={"readied": None})
                )
            ],
            self.rules,
        )
        for spec in held.attacks:
            aimed = retarget(state, state.combat or combat, spec)
            if aimed is None:
                continue
            state, outcomes = self._strike(state, aimed, scene, record)
            record.readied_attacks += outcomes
        return state
