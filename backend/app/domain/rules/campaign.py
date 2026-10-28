"""Campaign rules (architecture §7.4): every bound an AI proposal is checked against.

These are the app defaults; a campaign keeps its own copy once they are edited (FP-105,
`GameState.rules`). No provider, URL or secret fields (SEC-02/SEC-03).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.abilities import LearnSchedule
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
        enabled=True, max_friendly=2, max_hostile=6, frequency=1.0
    )  # §14.1: every enemy in the initiative order takes its turn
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
    # which levels bring the player abilities: each level, each nth or the fibonacci levels
    ability_schedule: LearnSchedule = LearnSchedule()
    max_abilities: int = Field(0, ge=0)  # the player's ability limit; 0 = none
    max_spells: int = Field(0, ge=0)  # the player's spell limit; 0 = none
    # at a limit: a new ability or spell is offered for one the player forgets (else none come)
    forget_to_learn: bool = False
    game_master_mode: bool = False  # FP-005/FP-007/FP-008/FP-010/FP-162: the GM tools
    # FP-167 (legacy /rp): no event extraction, plausibility, random events, NPC turns, plot
    rp_mode: bool = False
    ask_player: bool = True  # FP-019, legacy chat_tools.request_user_input_enabled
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
    max_memories: int = Field(30, ge=1)  # stored per NPC; the prompt shows the newest
    max_memories_to_recall: int = Field(10, ge=0)  # legacy config
    party_memory_interval: int = Field(12, ge=1)  # legacy party_generate_memory_interval
    lore_tokens: int = Field(2000, ge=0)  # FP-075, legacy findMatchingEntries maxTokens
    plot_interval: int = Field(10, ge=1)  # FP-024, legacy plot_summary_prompt_frequency
    mystery_cleanup_interval: int = Field(10, ge=1)  # FP-093, legacy mystery_box_cleanup
    max_mystery_threads: int = Field(3, ge=0)  # legacy mystery_threads.max_active
    max_open_mysteries: int = Field(3, ge=1)  # legacy max_unresolved_boxes_per_thread
    while_away: int = Field(30, ge=0)  # FP-028, legacy while_you_were_away_threshold_minutes
