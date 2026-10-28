"""NPC memories (FP-044, REL-3). Source: `api.js` `runNpcMemoriesPrompt` (on leaving a
location, and every `party_generate_memory_interval` turns for the party),
`prompts/_includes/npc-memories.njk`.

One AI call for all NPCs concerned (legacy: one per NPC): each may keep one memory of what it
witnessed and change how it feels about the player, through the normal disposition proposal.
Memories are kept newest-last, at most `max_memories`, and the prompt shows all of them (legacy
let a second prompt choose the important ones). Optional: an AI error skips the pass.
"""

import logging
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field

from app.ai.context import disposition_types, scene_prompt, system_prompt
from app.ai.gateway import AIError, AIGateway, Message, StructuredRequest, TextResult
from app.ai.proposals import apply_all, apply_changes
from app.ai.schemas.changes import DispositionChange, DispositionKind
from app.domain.characters.actor import Actor
from app.domain.characters.needs import Direction
from app.domain.commands import AddMemory, Command
from app.domain.fields import Label, Text
from app.domain.ids import Id
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import HistoryEntry

log = logging.getLogger(__name__)

PURPOSE = "npc_memories"
WITNESSED = {
    "player-input",
    "player-action",
    "npc-turn",
    "random-event",
    "scheduled-event-prose",
}


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FeelingChange(_Schema):
    kind: DispositionKind
    direction: Direction
    reason: Label = ""


class NpcMemory(_Schema):
    actor_id: Id
    memory: Text = Field("", description="One concise memory, or empty if nothing stuck.")
    dispositions: list[FeelingChange] = Field(default=[], max_length=3)


class NpcMemories(_Schema):
    npcs: list[NpcMemory] = Field(default=[], max_length=12)


def witnessed_at(state: GameState, location_id: str) -> list[HistoryEntry]:
    """The story at `location_id` since the player last arrived there."""
    entries: list[HistoryEntry] = []
    for entry in reversed(state.history):
        if entry.location_id != location_id:
            break
        if entry.kind in WITNESSED and entry.content:
            entries.append(entry)
    return entries[::-1]


class Memories:
    def __init__(
        self,
        gateway: AIGateway,
        rules: CampaignRules,
        *,
        turn_id: str | None = None,
        on_call: Callable[[str, TextResult, int], None] | None = None,
    ) -> None:
        self.gateway, self.rules = gateway, rules
        self.turn_id, self.on_call = turn_id, on_call

    async def remember(
        self, state: GameState, npcs: Sequence[Actor], entries: Sequence[HistoryEntry], at: str
    ) -> GameState:
        """Memories and disposition changes of `npcs` about `entries` (seen at `at`)."""
        npcs = [n for n in npcs if n.is_npc and not n.is_dead]
        if not npcs or not entries:
            return state
        req = StructuredRequest(
            purpose=PURPOSE,
            system=system_prompt(state.world, state.language),
            messages=[
                Message(
                    "user",
                    scene_prompt(
                        "npc_memories",
                        state,
                        at,
                        npcs=npcs,
                        entries=entries,
                        disposition_types=disposition_types(),
                    ),
                )
            ],
            schema=NpcMemories,
            turn_id=self.turn_id,
        )
        try:
            result = await self.gateway.complete_structured(req)
        except AIError as exc:
            log.warning("npc_memories_skipped", extra={"code": exc.code})
            return state
        if self.on_call:
            self.on_call(PURPOSE, result.result, result.format_attempts)
        allowed = {n.id for n in npcs}
        commands: list[Command] = []
        changes: list[DispositionChange] = []
        for entry in result.value.npcs:
            if entry.actor_id not in allowed:
                log.info("npc_memory_dropped", extra={"actor_id": entry.actor_id})
                continue
            allowed.discard(entry.actor_id)  # one entry per NPC
            if entry.memory.strip():
                memory = entry.memory.strip()
                commands.append(
                    AddMemory(actor_id=entry.actor_id, memory=memory, keep=self.rules.max_memories)
                )
            changes += [
                DispositionChange(
                    type="disposition",
                    actor_id=entry.actor_id,
                    kind=f.kind,
                    direction=f.direction,
                    reason=f.reason,
                )
                for f in entry.dispositions
            ]
        state = apply_all(state, commands, self.rules)
        return apply_changes(state, changes, self.rules, at=at).state

    async def on_leave(self, state: GameState, origin: str, staying: Sequence[str]) -> GameState:
        """The player left `origin`; the NPCs who stay there remember what happened."""
        npcs = [
            a
            for a in state.actors.values()
            if a.location_id == origin and a.id not in staying and not a.hidden_from_player
        ]
        return await self.remember(state, npcs, witnessed_at(state, origin), origin)

    async def party_interval(self, state: GameState, turn_number: int) -> GameState:
        """Every `party_memory_interval` turns the party remembers the recent story."""
        interval = self.rules.party_memory_interval
        player = state.actors[state.player_id]
        if turn_number % interval or not player.party_member_ids or player.location_id is None:
            return state
        npcs = [state.actors[m] for m in player.party_member_ids]
        entries = [e for e in state.history[-interval * 3 :] if e.kind in WITNESSED and e.content]
        return await self.remember(state, npcs, entries, player.location_id)
