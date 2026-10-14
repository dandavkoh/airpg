"""Campaign rules (architecture §7.4): every bound an AI proposal is checked against.

Start values; per-campaign editing follows with FP-105. Until then every campaign uses the
defaults, so the rules are not persisted (no format change).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import CharacterRules
from app.domain.characters.spells import SpellRules
from app.domain.items.barter import BarterRules
from app.domain.rules.checks import CheckRules
from app.domain.rules.combat import CombatRules
from app.domain.story.random_events import RandomEventRules


class NpcTurnRules(BaseModel):
    """Legacy `npc_turns` / `combat_npc_turns`. BUG-14: legacy read `maxFriendlyNpcsToAct`
    and `maxHostileNpcsToAct` while the YAML set `maxNpcsToAct`, so no hostile NPC ever
    acted; both limits are explicit here and both are used."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool
    max_friendly: int = Field(ge=0)
    max_hostile: int = Field(ge=0)
    frequency: float = Field(ge=0, le=1)  # chance per turn, rolled with the campaign RNG


class CampaignRules(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    character: CharacterRules = CharacterRules()
    checks: CheckRules = CheckRules()
    combat: CombatRules = CombatRules()
    npc_turns: NpcTurnRules = NpcTurnRules(
        enabled=False, max_friendly=1, max_hostile=1, frequency=0.3
    )
    combat_npc_turns: NpcTurnRules = NpcTurnRules(
        enabled=True, max_friendly=2, max_hostile=2, frequency=1.0
    )
    max_minutes_per_turn: int = Field(1440, ge=0)  # one game day
    max_travel_minutes: int = Field(7 * 1440, ge=0)
    max_status_minutes: int = Field(30 * 1440, ge=1)
    max_currency_change: int = Field(10_000, ge=0)
    max_item_quantity: int = Field(100, ge=1)
    max_new_entities_per_turn: int = Field(10, ge=0)  # things, NPCs, locations, quests
    max_schedule_minutes: int = Field(30 * 1440, ge=1)  # how far ahead events are scheduled
    max_event_resolutions: int = Field(3, ge=0)  # due events resolved per time advance
    max_event_failures: int = Field(3, ge=1)  # failed resolutions before an event is skipped
    random_events: RandomEventRules = RandomEventRules()
    barter: BarterRules = BarterRules()
    spells: SpellRules = SpellRules()
    max_quest_xp: int = Field(1000, ge=0)
    abilities_per_level: int = Field(3, ge=1)  # legacy player_abilities_per_level
    ability_options_per_level: int = Field(6, ge=1)  # legacy player_ability_options_per_level
    game_master_mode: bool = False  # FP-005/FP-007; switchable with the GM tools (B7)
    slop_attempts: int = Field(2, ge=0)  # legacy slop_remover_base_attempts; 0 = off
    summary_batch: int = Field(20, ge=4)  # entries summarized at once into a scene (FP-023)
    max_scene_summaries: int = Field(20, ge=1)  # shown in the prompt
    background_calls: int = Field(2, ge=0)  # AI calls of the background lane per turn
    offscreen_npcs: int = Field(5, ge=0)  # legacy offscreen_npc_activity_prompt_count
    quest_check_interval: int = Field(5, ge=1)  # legacy quest_checks.interval (turns)
    housekeeping_interval: int = Field(4, ge=1)  # legacy housekeeping.interval
    max_trackers: int = Field(15, ge=1)  # legacy housekeeping guidance
    implant_capacity: int = Field(1, ge=1)  # items per implant slot (legacy: unlimited)
    # legacy FACTION_REPUTATION_DELTA_SMALL / _LARGE
    faction_reputation_steps: dict[str, int] = {"small": 1, "large": 4}
    starting_reputation: tuple[int, int] = (-80, 20)  # legacy factions.starting_reputation
    faction_count: int = Field(7, ge=0)  # legacy factions.count
    max_memories: int = Field(30, ge=1)  # stored per NPC; the prompt shows the newest
    max_memories_to_recall: int = Field(10, ge=0)  # legacy config
    party_memory_interval: int = Field(12, ge=1)  # legacy party_generate_memory_interval
