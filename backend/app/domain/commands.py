"""Commands: every allowed state change of the P0 core loop (architecture §5, §7.4; TI-03).

Commands carry concrete values (ids, amounts); turning AI vocabulary such as magnitudes into
them is `app/ai/proposals.py`'s job. `apply` changes the state in place and raises
`RuleViolation` on a broken rule; callers apply to a copy and keep it only when every
command succeeded and `invariant_violations` is empty.
"""

from collections.abc import Container, Mapping
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters import abilities, dispositions
from app.domain.characters.actor import (
    ATTRIBUTE_BASELINE,
    SKILL_BASELINE,
    Ability,
    Actor,
    Journey,
    Sighting,
    add_status_effect,
    attribute_growth,
    change_health,
    finalize_turn,
    incapacitate,
    increase_skill,
    kill,
    max_health,
    point_pools,
    preserve_health_ratio,
    reconcile_health,
    remove_status_effect,
    revive,
    set_attribute,
    set_level,
)
from app.domain.characters.gear import equip, equipped_items, unequip
from app.domain.characters.inventory import adjust_currency, transfer
from app.domain.characters.needs import (
    Direction,
    Magnitude,
    apply_need_change,
    default_need_bars,
)
from app.domain.characters.skills import SkillDefinition, SkillRegistry
from app.domain.characters.spells import Spell, SpellText
from app.domain.characters.status_effects import StatusEffect, StatusText
from app.domain.characters.ticks import advance_time
from app.domain.encounter import Combat
from app.domain.errors import RuleViolation
from app.domain.fields import Count, Level, Name, Text
from app.domain.hiding import contest, hidden_here
from app.domain.ids import Id
from app.domain.items.barter import BarterSession
from app.domain.items.thing import Thing
from app.domain.modifiers import external_modifiers
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.progression import award_experience
from app.domain.state import GameState
from app.domain.story import mysteries
from app.domain.story.factions import Faction
from app.domain.story.history import HistoryEntry, SceneSummary
from app.domain.story.lorebooks import Lorebook
from app.domain.story.plot import PlotNotes
from app.domain.story.quests import Quest
from app.domain.story.trackers import Tracker
from app.domain.world import living, vehicles
from app.domain.world.calendar import Calendar
from app.domain.world.exits import Exit
from app.domain.world.location import Location
from app.domain.world.region import Region, RegionStub
from app.domain.world.scheduled_events import EventStatus, ScheduledEvent
from app.domain.world.time import GameTime
from app.domain.world.weather import update_weather


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Holder(_Command):
    """Who holds things: an actor's inventory, an actor's barter stock (`trade`), a
    location or a container."""

    kind: Literal["actor", "trade", "location", "container"]
    id: Id


class AddThing(_Command):
    type: Literal["add_thing"] = "add_thing"
    thing: Thing
    count: Count = 1
    holder: Holder


class MoveThing(_Command):
    """Move a whole stack, or part of it into a new stack `new_id` (a copy of the thing)."""

    type: Literal["move_thing"] = "move_thing"
    thing_id: Id
    count: Count
    source: Holder
    target: Holder
    new_id: Id | None = None


class SplitStack(_Command):
    """Part of a stack becomes its own stack `new_id` (a copy) at the same holder."""

    type: Literal["split_stack"] = "split_stack"
    thing_id: Id
    count: Count
    holder: Holder
    new_id: Id


class MergeStacks(_Command):
    """Stacks of the same thing at one holder become one (`keep_id`); the others are gone."""

    type: Literal["merge_stacks"] = "merge_stacks"
    keep_id: Id
    merge_ids: list[Id] = Field(min_length=1)
    holder: Holder


class InstallModule(_Command):
    """FP-180 (legacy `ItemModuleSystem` install): a module into a free slot of its type of an
    equippable base item. Stacked base or module items give up one piece (`*_split_id`);
    a module held elsewhere moves to the base item's holder."""

    type: Literal["install_module"] = "install_module"
    base_id: Id
    module_id: Id
    slot_type: Id | None = None
    base_split_id: Id | None = None
    module_split_id: Id | None = None


class RemoveModule(_Command):
    """The module stays with the base item's holder as a loose thing."""

    type: Literal["remove_module"] = "remove_module"
    base_id: Id
    module_id: Id


class InstallImplant(_Command):
    """FP-181 (legacy `ActorAttachmentSystem.install`); `capacity` per slot closes the legacy
    gap of unlimited slots."""

    type: Literal["install_implant"] = "install_implant"
    actor_id: Id
    item_id: Id
    slot: Id | None = None
    capacity: int = Field(1, ge=1)


class RemoveImplant(_Command):
    type: Literal["remove_implant"] = "remove_implant"
    actor_id: Id
    item_id: Id


class SpendNeed(_Command):
    """An exact cost from a need bar, e.g. mana for a spell (FP-182); never below zero."""

    type: Literal["spend_need"] = "spend_need"
    actor_id: Id
    bar_id: Id
    amount: float = Field(gt=0)


class LearnSpell(_Command):
    type: Literal["learn_spell"] = "learn_spell"
    actor_id: Id
    spell: Spell


class QueueSpell(_Command):
    """Learned at the player's spell limit with `forget_to_learn`: it waits until the player
    forgets a spell for it or lets it go (`SwapSpell`)."""

    type: Literal["queue_spell"] = "queue_spell"
    actor_id: Id
    spell: Spell


class SwapSpell(_Command):
    """Answers the oldest waiting spell: `forget_spell_id` makes room for it, None lets it go."""

    type: Literal["swap_spell"] = "swap_spell"
    actor_id: Id
    forget_spell_id: Id | None


class RemoveSpell(_Command):
    type: Literal["remove_spell"] = "remove_spell"
    actor_id: Id
    spell_id: Id


class EditSpell(_Command):
    """A learned spell gets a new name, texts or mana usage (FP-182); its id stays."""

    type: Literal["edit_spell"] = "edit_spell"
    actor_id: Id
    spell_id: Id
    text: SpellText


class RemoveThing(_Command):
    """Used up or destroyed; a stack that reaches 0 is gone, with its thing."""

    type: Literal["remove_thing"] = "remove_thing"
    thing_id: Id
    count: Count
    holder: Holder


class ChangeHealth(_Command):
    type: Literal["change_health"] = "change_health"
    actor_id: Id
    delta: float


class AddStatusEffect(_Command):
    type: Literal["add_status_effect"] = "add_status_effect"
    actor_id: Id
    effect: StatusEffect


class EditStatusEffect(_Command):
    """The player rewrites a status effect (name, description, time left); its id, modifiers
    and need-bar deltas stay, so health is not touched."""

    type: Literal["edit_status_effect"] = "edit_status_effect"
    actor_id: Id
    effect_id: Id
    text: StatusText


class RemoveStatusEffect(_Command):
    type: Literal["remove_status_effect"] = "remove_status_effect"
    actor_id: Id
    effect_id: Id


class ChangeNeed(_Command):
    type: Literal["change_need"] = "change_need"
    actor_id: Id
    bar_id: Id
    direction: Direction
    magnitude: Magnitude


class ChangeCurrency(_Command):
    type: Literal["change_currency"] = "change_currency"
    actor_id: Id
    delta: int


class AwardXp(_Command):
    type: Literal["award_xp"] = "award_xp"
    actor_id: Id
    amount: float = Field(ge=0)
    capped: bool = True  # False only for amounts the rules compute (defeat XP)


class AddSkill(_Command):
    """A new skill in the campaign registry (FP-032); actors do not get it automatically."""

    type: Literal["add_skill"] = "add_skill"
    skill: SkillDefinition


class SetCondition(_Command):
    """Death or incapacitation (FP-037); a dead actor drops its inventory where it is."""

    type: Literal["set_condition"] = "set_condition"
    actor_id: Id
    outcome: Literal["dead", "incapacitated"]


class CountDownCorpses(_Command):
    """Once per committed turn: corpses count down and leave the scene at 0 (FP-037)."""

    type: Literal["count_down_corpses"] = "count_down_corpses"


class Equip(_Command):
    """Equip an inventory item (FP-043); without `slot` the first free slot of its type."""

    type: Literal["equip"] = "equip"
    actor_id: Id
    item_id: Id
    slot: Id | None = None


class Unequip(_Command):
    type: Literal["unequip"] = "unequip"
    actor_id: Id
    item_id: Id


class AddActor(_Command):
    type: Literal["add_actor"] = "add_actor"
    actor: Actor


class MoveActor(_Command):
    """`location_id=None` takes the actor offscreen; leaving also leaves the player's party."""

    type: Literal["move_actor"] = "move_actor"
    actor_id: Id
    location_id: Id | None


class AddLocation(_Command):
    type: Literal["add_location"] = "add_location"
    location: Location


class AddExit(_Command):
    type: Literal["add_exit"] = "add_exit"
    exit: Exit


class RemoveExit(_Command):
    type: Literal["remove_exit"] = "remove_exit"
    exit_id: Id


class UpdateLocation(_Command):
    """Replace a location record (same id), e.g. when a stub is expanded (FP-062)."""

    type: Literal["update_location"] = "update_location"
    location: Location


class AddRegion(_Command):
    type: Literal["add_region"] = "add_region"
    region: Region


class AddRegionStub(_Command):
    type: Literal["add_region_stub"] = "add_region_stub"
    stub: RegionStub


class RemoveLocation(_Command):
    """FP-074, legacy `DELETE /api/locations/:id`: the place, every exit to or from it and the
    things lying there (with their contents). Nobody may be there (legacy deleted the NPCs);
    an unexplored region whose entrance stub it is goes with it. Older snapshots keep it."""

    type: Literal["remove_location"] = "remove_location"
    location_id: Id


class RemoveRegionStub(_Command):
    """The pending region was generated; the stub's id lives on as the region's id."""

    type: Literal["remove_region_stub"] = "remove_region_stub"
    stub_id: Id


class SetCalendar(_Command):
    """FP-070, legacy `PUT /api/calendar`: the same day under another calendar. Refused when
    a region's weather or an NPC routine relies on a season the new one lacks."""

    type: Literal["set_calendar"] = "set_calendar"
    calendar: Calendar


class SetFavorite(_Command):
    """FP-067."""

    type: Literal["set_favorite"] = "set_favorite"
    location_id: Id
    favorite: bool


class VisitLocation(_Command):
    """The player is here: marks the visit and who was seen. `arrive` at a place visited
    before first records what happened meanwhile (FP-028); `teleport` (FAST-6) only marks
    the visit, like legacy `/teleport`."""

    type: Literal["visit_location"] = "visit_location"
    location_id: Id
    mode: Literal["arrive", "leave", "teleport"] = "arrive"


class AddHistory(_Command):
    type: Literal["add_history"] = "add_history"
    entry: HistoryEntry


class AdvanceTime(_Command):
    type: Literal["advance_time"] = "advance_time"
    minutes: int = Field(ge=0)


class UpdateThing(_Command):
    """Replace a thing's record (same id), e.g. a changed description. Holding and stacks
    stay as they are."""

    type: Literal["update_thing"] = "update_thing"
    thing: Thing


class AddScheduledEvent(_Command):
    type: Literal["add_scheduled_event"] = "add_scheduled_event"
    event: ScheduledEvent


class SettleScheduledEvent(_Command):
    """A due event happened (resolved), did not make sense (skipped) or its changes were
    rejected (failed: stays pending until `max_failures`, then skipped)."""

    type: Literal["settle_scheduled_event"] = "settle_scheduled_event"
    event_id: Id
    outcome: Literal["resolved", "skipped", "failed"]
    summary: str = ""
    player_prose: str = ""
    max_failures: int = Field(3, ge=1)


class UseRandomEventSeed(_Command):
    """A location or region seed is used up when drawn (FP-018)."""

    type: Literal["use_random_event_seed"] = "use_random_event_seed"
    kind: Literal["location", "region"]
    id: Id
    seed: str


class SetCombat(_Command):
    """A fight starts or ends; an ending fight drops its initiative order."""

    type: Literal["set_combat"] = "set_combat"
    in_combat: bool


class SetInitiative(_Command):
    """The initiative order and round (rules §14.1), built by `domain/initiative.py`; an
    order means a fight is under way."""

    type: Literal["set_initiative"] = "set_initiative"
    combat: Combat | None


class ChangeDisposition(_Command):
    """One `typical_step` on one axis (FP-040)."""

    type: Literal["change_disposition"] = "change_disposition"
    actor_id: Id
    target_id: Id
    kind: Id
    direction: Literal["increase", "decrease"]


class Befriend(_Command):
    """Legacy `hostile_to_friendly`."""

    type: Literal["befriend"] = "befriend"
    actor_id: Id


class SetRelationship(_Command):
    """A directed NPC → NPC relationship label (FP-045); `None` removes it."""

    type: Literal["set_relationship"] = "set_relationship"
    actor_id: Id
    target_id: Id
    label: str | None


class ChangeStanding(_Command):
    """The player's standing with a faction (FP-046)."""

    type: Literal["change_standing"] = "change_standing"
    faction_id: Id
    delta: int


class SetPartyMember(_Command):
    """An NPC joins or leaves the player's party (FP-041)."""

    type: Literal["set_party_member"] = "set_party_member"
    actor_id: Id
    member: bool


class AddFaction(_Command):
    type: Literal["add_faction"] = "add_faction"
    faction: Faction


class UpdateFaction(_Command):
    type: Literal["update_faction"] = "update_faction"
    faction: Faction


class RemoveFaction(_Command):
    """Only when nothing refers to it any more."""

    type: Literal["remove_faction"] = "remove_faction"
    faction_id: Id


class AddMemory(_Command):
    """An important memory of an NPC (FP-044); the oldest beyond `keep` are dropped."""

    type: Literal["add_memory"] = "add_memory"
    actor_id: Id
    memory: str
    keep: int = Field(30, ge=1)


class SetBarterSession(_Command):
    type: Literal["set_barter_session"] = "set_barter_session"
    session: BarterSession


class EndBarterSession(_Command):
    type: Literal["end_barter_session"] = "end_barter_session"
    session_id: Id


class SetTradeState(_Command):
    """Refusal to trade until a time; the time of the last stock refresh."""

    type: Literal["set_trade_state"] = "set_trade_state"
    actor_id: Id
    refused_until: GameTime | None
    stock_updated: GameTime | None


class AddQuestOffer(_Command):
    type: Literal["add_quest_offer"] = "add_quest_offer"
    quest: Quest


class AnswerQuestOffer(_Command):
    """Accepting moves the offer into the journal (legacy `resolveConfirmation`)."""

    type: Literal["answer_quest_offer"] = "answer_quest_offer"
    quest_id: Id
    accept: bool


class ClaimQuestReward(_Command):
    """Marks the reward as given; a second claim is a rule violation (exactly once)."""

    type: Literal["claim_quest_reward"] = "claim_quest_reward"
    quest_id: Id


class AdjustDisposition(_Command):
    """A computed disposition change (quest rewards), clamped to the range."""

    type: Literal["adjust_disposition"] = "adjust_disposition"
    actor_id: Id
    target_id: Id
    kind: Id
    delta: int


class SetQuestPaused(_Command):
    type: Literal["set_quest_paused"] = "set_quest_paused"
    quest_id: Id
    paused: bool


class RemoveQuest(_Command):
    """The player abandons a quest."""

    type: Literal["remove_quest"] = "remove_quest"
    quest_id: Id


class SetTracker(_Command):
    """Add or replace a tracker (FP-053)."""

    type: Literal["set_tracker"] = "set_tracker"
    tracker: Tracker


class RemoveTracker(_Command):
    type: Literal["remove_tracker"] = "remove_tracker"
    tracker_id: Id


class SetAbilityOptions(_Command):
    """Generated options for a pending ability level (FP-034)."""

    type: Literal["set_ability_options"] = "set_ability_options"
    actor_id: Id
    level: int = Field(ge=1)
    options: list[Ability]


class ChooseAbilities(_Command):
    type: Literal["choose_abilities"] = "choose_abilities"
    actor_id: Id
    level: int = Field(ge=1)
    selected: list[str]
    declined: list[str] = []
    forgotten: list[str] = []  # at the limit: one known ability for each one picked
    required: int = Field(3, ge=1)
    options_per_level: int = Field(6, ge=1)
    limit: int = Field(0, ge=0)
    forget: bool = False
    schedule: abilities.LearnSchedule = abilities.EVERY_LEVEL


class AddAbility(_Command):
    """The player adds an ability of their own (FP-034), within `max_abilities`."""

    type: Literal["add_ability"] = "add_ability"
    actor_id: Id
    ability: Ability


class ForgetAbility(_Command):
    type: Literal["forget_ability"] = "forget_ability"
    actor_id: Id
    name: Name


class GrantAbilities(_Command):
    """Abilities for a new character or an NPC's level-up; at most `required` per level of the
    owner in all (abilities have no level of their own)."""

    type: Literal["grant_abilities"] = "grant_abilities"
    actor_id: Id
    abilities: list[Ability]
    required: int = Field(3, ge=1)


class IncreaseAttribute(_Command):
    """Spend one free attribute point (FP-033); the pool and the bounds are checked."""

    type: Literal["increase_attribute"] = "increase_attribute"
    actor_id: Id
    attribute_id: Id


class IncreaseSkill(_Command):
    """Spend skill points (legacy `increaseSkill`, PROG-8)."""

    type: Literal["increase_skill"] = "increase_skill"
    actor_id: Id
    skill_id: Id
    amount: int = Field(1, ge=1)


class RaiseAttributes(_Command):
    """NPC level-up (B8-03): spends exactly the attribute pool's growth since `from_level`
    (legacy `computeNpcLevelUpAttributeBudget`); NPC attributes come from ratings, not the
    pool, so their free points say nothing."""

    type: Literal["raise_attributes"] = "raise_attributes"
    actor_id: Id
    from_level: int = Field(ge=1)
    points: dict[Id, int] = {}


class AddSceneSummary(_Command):
    """FP-023: covers the history from the end of the previous summary to `end_entry_id`."""

    type: Literal["add_scene_summary"] = "add_scene_summary"
    scene: SceneSummary


class SetGuidance(_Command):
    type: Literal["set_guidance"] = "set_guidance"
    text: str = Field(max_length=4000)


class SetShortDescription(_Command):
    """FP-079: fills a missing short description (an existing one is never overwritten)."""

    type: Literal["set_short_description"] = "set_short_description"
    kind: Literal["actor", "location", "thing"]
    id: Id
    text: str = Field(min_length=1, max_length=500)


class OffscreenUpdate(_Command):
    """NF-14: an important NPC's own doings: new goals, an errand with travel time."""

    type: Literal["offscreen_update"] = "offscreen_update"
    actor_id: Id
    goals: list[str] | None = None
    errand: Journey | None = None


class CheckOffscreen(_Command):
    type: Literal["check_offscreen"] = "check_offscreen"


class AddQuest(_Command):
    type: Literal["add_quest"] = "add_quest"
    quest: Quest


class CompleteObjective(_Command):
    type: Literal["complete_objective"] = "complete_objective"
    quest_id: Id
    objective_id: Id


# --- game master tools (FP-162, FP-105); only reachable with `game_master_mode` -------------


class Revive(_Command):
    """Legacy `/heal`: alive, able and at full health."""

    type: Literal["revive"] = "revive"
    actor_id: Id


class SetLevel(_Command):
    type: Literal["set_level"] = "set_level"
    actor_id: Id
    level: Level


class SetNeed(_Command):
    """A stored need bar to a value, clamped to the bar (legacy `/needbars`, `/refill_needs`)."""

    type: Literal["set_need"] = "set_need"
    actor_id: Id
    bar_id: Id
    value: float


class SetLastSeen(_Command):
    type: Literal["set_last_seen"] = "set_last_seen"
    actor_id: Id
    sighting: Sighting | None


class ResetSkills(_Command):
    """Every skill back to the baseline: the points are free to spend again."""

    type: Literal["reset_skills"] = "reset_skills"
    actor_id: Id


class ResetAttributes(_Command):
    """Every attribute back to the baseline: the points are free to spend again (FP-033)."""

    type: Literal["reset_attributes"] = "reset_attributes"
    actor_id: Id


class ForgetSpells(_Command):
    """All learned and waiting spells are dropped (FP-182); new ones come from the story."""

    type: Literal["forget_spells"] = "forget_spells"
    actor_id: Id


class ForgetAbilities(_Command):
    """All abilities are dropped: for the player the selection (FP-034) opens again."""

    type: Literal["forget_abilities"] = "forget_abilities"
    actor_id: Id


class EditAbility(_Command):
    """A known ability gets a new name, descriptions or type (FP-034)."""

    type: Literal["edit_ability"] = "edit_ability"
    actor_id: Id
    name: Name
    ability: Ability


class SetRules(_Command):
    type: Literal["set_rules"] = "set_rules"
    rules: CampaignRules | None


# --- vehicles and hiding (FP-068, FP-052) -----------------------------------------------


class SetLorebook(_Command):
    type: Literal["set_lorebook"] = "set_lorebook"
    lorebook: Lorebook


class RemoveLorebook(_Command):
    type: Literal["remove_lorebook"] = "remove_lorebook"
    lorebook_id: Id


class NoteMystery(_Command):
    """FP-093: a private mystery note, within the thread limits of the rules."""

    type: Literal["note_mystery"] = "note_mystery"
    box_id: Id | None = None
    name: Name
    text: Text = ""
    thread: Name | None = None
    resolved: bool = False


class SetPlot(_Command):
    type: Literal["set_plot"] = "set_plot"
    plot: PlotNotes


class MarkMysteriesChecked(_Command):
    type: Literal["mark_mysteries_checked"] = "mark_mysteries_checked"
    turn: int = Field(ge=0)


class UpdateRegion(_Command):
    """Replace a region's record (same id); its locations stay where they are."""

    type: Literal["update_region"] = "update_region"
    region: Region


class SetImage(_Command):
    """FP-049/FP-130/FP-131: the picture of an entity (`None` removes it)."""

    type: Literal["set_image"] = "set_image"
    kind: Literal["actor", "location", "thing", "faction", "exit"]
    id: Id
    image_id: Id | None


class UpdateActor(_Command):
    """FP-050: replace a character's record (same id). Inventory, gear and position stay
    with their own commands; the state invariants check the rest."""

    type: Literal["update_actor"] = "update_actor"
    actor: Actor


class DepartVehicle(_Command):
    """The vehicle undocks and travels; it arrives in `AdvanceTime` (TIME-5)."""

    type: Literal["depart_vehicle"] = "depart_vehicle"
    vehicle_id: Id
    destination_id: Id
    minutes: int = Field(ge=1)


class SetHidden(_Command):
    """Reveal (or, for a living character, conceal) without a check."""

    type: Literal["set_hidden"] = "set_hidden"
    actor_id: Id
    hidden: bool


class CheckHidden(_Command):
    """HIDE-1/HIDE-7: one automatic perception check for each hidden character that shares
    the player's place for the first time this turn (`seen_before`: here at its start)."""

    type: Literal["check_hidden"] = "check_hidden"
    seen_before: list[Id] = []


class TryToHide(_Command):
    """HIDE-4: the character's hiding against the player's perception; hidden only on
    success (rolled with the campaign RNG)."""

    type: Literal["try_to_hide"] = "try_to_hide"
    actor_id: Id


Command = Annotated[
    AddThing
    | MoveThing
    | SplitStack
    | MergeStacks
    | InstallModule
    | RemoveModule
    | InstallImplant
    | RemoveImplant
    | SpendNeed
    | LearnSpell
    | EditSpell
    | QueueSpell
    | SwapSpell
    | RemoveSpell
    | RemoveThing
    | ChangeHealth
    | AddStatusEffect
    | EditStatusEffect
    | RemoveStatusEffect
    | ChangeNeed
    | ChangeCurrency
    | AwardXp
    | AddSkill
    | SetCondition
    | CountDownCorpses
    | Equip
    | Unequip
    | AddActor
    | MoveActor
    | AddLocation
    | AddExit
    | RemoveExit
    | UpdateLocation
    | AddRegion
    | AddRegionStub
    | RemoveRegionStub
    | RemoveLocation
    | VisitLocation
    | SetFavorite
    | SetCalendar
    | AddHistory
    | AdvanceTime
    | UpdateThing
    | AddScheduledEvent
    | SettleScheduledEvent
    | UseRandomEventSeed
    | SetCombat
    | SetInitiative
    | ChangeDisposition
    | Befriend
    | SetRelationship
    | ChangeStanding
    | SetPartyMember
    | AddFaction
    | UpdateFaction
    | RemoveFaction
    | AddMemory
    | SetBarterSession
    | EndBarterSession
    | SetTradeState
    | OffscreenUpdate
    | CheckOffscreen
    | AddSceneSummary
    | SetGuidance
    | SetShortDescription
    | SetAbilityOptions
    | ChooseAbilities
    | GrantAbilities
    | IncreaseAttribute
    | IncreaseSkill
    | RaiseAttributes
    | AddQuest
    | AddQuestOffer
    | AnswerQuestOffer
    | ClaimQuestReward
    | AdjustDisposition
    | SetQuestPaused
    | RemoveQuest
    | SetTracker
    | RemoveTracker
    | CompleteObjective
    | Revive
    | SetLevel
    | SetNeed
    | SetLastSeen
    | ResetSkills
    | ResetAttributes
    | ForgetSpells
    | ForgetAbilities
    | EditAbility
    | AddAbility
    | ForgetAbility
    | SetRules
    | SetLorebook
    | RemoveLorebook
    | NoteMystery
    | SetPlot
    | MarkMysteriesChecked
    | UpdateRegion
    | SetImage
    | UpdateActor
    | DepartVehicle
    | SetHidden
    | CheckHidden
    | TryToHide,
    Field(discriminator="type"),
]


def _remove_location(state: GameState, location_id: str) -> None:
    loc = state.locations.get(location_id)
    if loc is None:
        raise _missing("location", location_id)
    here = sorted(a.name for a in state.actors.values() if a.location_id == location_id)
    if here:
        raise RuleViolation("location_occupied", f"still here: {', '.join(here)}")
    things = list(loc.things)
    while things:  # with everything inside containers
        thing = state.things.pop(things.pop(), None)
        things += list(thing.contents) if thing else []
    del state.locations[location_id]
    state.exits = {
        k: e
        for k, e in state.exits.items()
        if location_id not in (e.from_location_id, e.to_location_id)
    }
    if loc.stub and loc.stub.region_stub_id:
        state.region_stubs.pop(loc.stub.region_stub_id, None)
    for region in state.regions.values():
        if region.entrance_location_id == location_id:
            inside = sorted(
                i for i, other in state.locations.items() if other.region_id == region.id
            )
            region.entrance_location_id = inside[0] if inside else None  # legacy fallback
    for other in state.locations.values():
        if other.stub and other.stub.origin_location_id == location_id:
            other.stub.origin_location_id = None  # only context for its generation
    for actor in state.actors.values():
        if actor.previous_location_id == location_id:
            actor.previous_location_id = None
        if actor.last_seen and actor.last_seen.location_id == location_id:
            actor.last_seen = None


def _missing(what: str, id: str) -> RuleViolation:
    return RuleViolation("unknown_reference", f"unknown {what} {id!r}")


def actor(state: GameState, actor_id: str) -> Actor:
    if actor_id not in state.actors:
        raise _missing("actor", actor_id)
    return state.actors[actor_id]


def held(state: GameState, holder: Holder) -> dict[str, int]:
    """The id -> count mapping of a holder."""
    if holder.kind == "actor":
        return actor(state, holder.id).inventory
    if holder.kind == "trade":
        return actor(state, holder.id).trade_inventory
    if holder.kind == "location":
        if holder.id not in state.locations:
            raise _missing("location", holder.id)
        return state.locations[holder.id].things
    thing = state.things.get(holder.id)
    if thing is None or not thing.is_container:
        raise _missing("container", holder.id)
    return thing.contents


def holder_of(state: GameState, thing_id: str) -> Holder:
    """Who holds a thing (each thing has exactly one holder, see the state invariants)."""
    for a in state.actors.values():
        if thing_id in a.inventory:
            return Holder(kind="actor", id=a.id)
        if thing_id in a.trade_inventory:
            return Holder(kind="trade", id=a.id)
    for loc in state.locations.values():
        if thing_id in loc.things:
            return Holder(kind="location", id=loc.id)
    for t in state.things.values():
        if thing_id in t.contents:
            return Holder(kind="container", id=t.id)
    raise RuleViolation("unknown_reference", f"unknown thing {thing_id!r}")


def _single(state: GameState, holder: Holder, thing_id: str, split_id: str | None) -> str:
    """The id of one piece of a stack: the thing itself, or a split-off copy."""
    items = held(state, holder)
    if items[thing_id] == 1:
        return thing_id
    if split_id is None:
        raise RuleViolation("new_id_required", f"{thing_id!r} is stacked; one piece needs an id")
    _new(state.things, split_id, "thing")
    state.things[split_id] = state.things[thing_id].model_copy(update={"id": split_id}, deep=True)
    items[thing_id] -= 1
    items[split_id] = 1
    return split_id


def _owner_health(
    state: GameState, holder: Holder, rules: CampaignRules
) -> tuple[Actor | None, int]:
    if holder.kind != "actor":
        return None, 0
    owner = state.actors[holder.id]
    return owner, max_health(owner, rules.character, external_modifiers(state, owner))


def _keep_ratio(state: GameState, owner: Actor | None, before: int, rules: CampaignRules) -> None:
    if owner is not None:
        after = max_health(owner, rules.character, external_modifiers(state, owner))
        preserve_health_ratio(owner, before, after)


def _record_moves(state: GameState, moves: list[living.Movement]) -> None:
    """NF-14: comings and goings where the player is become history entries."""
    here = state.actors[state.player_id].location_id
    for move in moves:
        if here not in (move.from_location_id, move.to_location_id):
            continue
        npc = state.actors[move.actor_id]
        leaving = move.from_location_id == here
        other = state.locations[move.to_location_id if leaving else move.from_location_id]
        state.history.append(
            HistoryEntry(
                id=f"h-world-{len(state.history) + 1}-{npc.id}"[:64],
                role="system",
                kind="npc-departed" if leaving else "npc-arrived",
                content=f"{npc.name} {'→' if leaving else '←'} {other.name}",
                location_id=here,
                time=move.at,
            )
        )


def _note(state: GameState, kind: str, content: str) -> None:
    here = state.actors[state.player_id].location_id
    state.history.append(
        HistoryEntry(
            id=f"h-{kind}-{len(state.history) + 1}"[:64],
            role="system",
            kind=kind,
            content=content,
            location_id=here,
            time=state.time,
        )
    )


def _record_arrivals(state: GameState, arrivals: list[tuple[str, str]]) -> None:
    """FP-068: an arrival the player is part of (aboard or waiting there) enters the history."""
    here = state.actors[state.player_id].location_id
    for vehicle_id, destination_id in arrivals:
        if here not in (vehicle_id, destination_id):
            continue
        ride, place = state.locations[vehicle_id], state.locations[destination_id]
        _note(state, "vehicle-arrived", f"{ride.name} → {place.name}")


def in_party(state: GameState, actor_id: str) -> bool:
    return actor_id in state.actors[state.player_id].party_member_ids


def _new(collection: Container[str], id: str, what: str) -> None:
    if id in collection:
        raise RuleViolation("duplicate_id", f"{what} {id!r} already exists")


def _equipped(state: GameState, holder: Holder) -> frozenset[str]:
    return equipped_items(state.actors[holder.id]) if holder.kind == "actor" else frozenset()


def _die(state: GameState, target: Actor) -> None:
    """Death by rule (FP-037): an explicit `dead`, or health run down to 0. The inventory drops
    where the body lies; with no location the corpse keeps it."""
    dropped = kill(target, in_player_party=in_party(state, target.id))
    target.hidden_from_player = False  # HIDE-6: a corpse is seen
    target.implants = {}  # they left the body with the inventory
    if target.location_id is None:
        target.inventory = dropped
        return
    floor = state.locations[target.location_id].things
    for item_id, count in dropped.items():
        floor[item_id] = floor.get(item_id, 0) + count


def _check_new_spell(learner: Actor, spell: Spell) -> None:
    """A new spell's name and id are not known yet, nor waiting to be learned."""
    known = [*learner.spells, *learner.pending_spells]
    if any(normalize(s.name) == normalize(spell.name) for s in known):
        raise RuleViolation("already_known", f"{learner.name} knows {spell.name!r}")
    _new({s.id for s in known}, spell.id, "spell")


def apply(state: GameState, command: Command, rules: CampaignRules) -> None:
    """Apply one command in place; raises `RuleViolation` without a defined partial state
    (callers work on a copy)."""
    character = rules.character
    command = command.model_copy(deep=True)  # the state never shares objects with a command
    match command:
        case AddThing(thing=thing, count=count, holder=holder):
            _new(state.things, thing.id, "thing")
            target = held(state, holder)
            state.things[thing.id] = thing
            target[thing.id] = count
        case MoveThing(thing_id=thing_id, count=count, source=source, target=target, new_id=nid):
            if thing_id not in state.things:
                raise _missing("thing", thing_id)
            source_items = held(state, source)
            target_items = held(state, target)
            if source_items is target_items:
                raise RuleViolation("same_holder", "source and target are the same")
            whole = count == source_items.get(thing_id)
            for module_id in state.things[thing_id].installed_module_ids if whole else []:
                target_items[module_id] = source_items.pop(module_id)  # modules come along
            if whole and source.kind == "actor":  # legacy inventory sync: implants let go
                owner = state.actors[source.id]
                owner.implants = {
                    slot: [i for i in ids if i != thing_id] for slot, ids in owner.implants.items()
                }
            if nid is not None and count < source_items.get(thing_id, 0):
                _new(state.things, nid, "thing")
                state.things[nid] = state.things[thing_id].model_copy(update={"id": nid})
            transfer(
                source_items,
                target_items,
                thing_id,
                count,
                new_id=nid,
                equipped=_equipped(state, source),
            )
        case SplitStack(thing_id=thing_id, count=count, holder=holder, new_id=nid):
            items = held(state, holder)
            stack = items.get(thing_id, 0)
            if not 0 < count < stack:
                raise RuleViolation("invalid_quantity", f"split 1..{stack - 1} of {thing_id!r}")
            _new(state.things, nid, "thing")
            if state.things[thing_id].is_container:
                raise RuleViolation("invalid_action", "containers are not split")
            state.things[nid] = state.things[thing_id].model_copy(update={"id": nid}, deep=True)
            items[thing_id] = stack - count
            items[nid] = count
        case MergeStacks(keep_id=keep_id, merge_ids=merge_ids, holder=holder):
            items = held(state, holder)
            keep = state.things.get(keep_id)
            if keep is None or keep_id not in items or keep_id in merge_ids:
                raise _missing("stack", keep_id)
            if len(set(merge_ids)) != len(merge_ids):
                raise RuleViolation("duplicate_id", "each stack only once")
            equipped = _equipped(state, holder)
            for mid in merge_ids:
                other = state.things.get(mid)
                if other is None or mid not in items:
                    raise _missing("stack", mid)
                if normalize(other.name) != normalize(keep.name) or other.kind != keep.kind:
                    raise RuleViolation("different_things", f"{mid!r} is not {keep.name!r}")
                if mid in equipped or keep_id in equipped:
                    raise RuleViolation("equipped", "equipped items cannot be merged")
                if other.is_container or keep.is_container or other.installed_module_ids:
                    raise RuleViolation("invalid_action", "containers and fitted items stay apart")
                items[keep_id] += items.pop(mid)
                del state.things[mid]
        case InstallModule(base_id=base_id, module_id=module_id, slot_type=slot_type):
            base, module = state.things.get(base_id), state.things.get(module_id)
            if base is None or module is None:
                raise _missing("thing", base_id if base is None else module_id)
            if base_id == module_id:
                raise RuleViolation("invalid_action", "a thing cannot hold itself as a module")
            if module.module_type is None:
                raise RuleViolation("not_a_module", f"{module.name!r} is not a module")
            if not base.module_slots:
                raise RuleViolation("no_module_slots", f"{base.name!r} has no module slots")
            if slot_type is not None and slot_type != module.module_type:
                raise RuleViolation("wrong_slot", f"{module.name!r} fits {module.module_type!r}")
            if any(module_id in t.installed_module_ids for t in state.things.values()):
                raise RuleViolation("already_installed", f"{module.name!r} is installed")
            if module.installed_module_ids or module.module_slots:
                raise RuleViolation("invalid_action", "a module cannot carry modules")
            used = [state.things[i].module_type for i in base.installed_module_ids]
            slots = [s.type for s in base.module_slots]
            if slots.count(module.module_type) <= used.count(module.module_type):
                raise RuleViolation("slots_full", f"no free {module.module_type!r} slot")
            base_holder, module_holder = holder_of(state, base_id), holder_of(state, module_id)
            if module_id in _equipped(state, module_holder):
                raise RuleViolation("item_equipped", f"unequip {module.name!r} first")
            module_owner, before = _owner_health(state, base_holder, rules)
            piece = _single(state, module_holder, module_id, command.module_split_id)
            base_piece = _single(state, base_holder, base_id, command.base_split_id)
            if module_holder != base_holder:
                held(state, base_holder)[piece] = held(state, module_holder).pop(piece)
            state.things[base_piece].installed_module_ids.append(piece)
            _keep_ratio(state, module_owner, before, rules)
        case RemoveModule(base_id=base_id, module_id=module_id):
            base = state.things.get(base_id)
            if base is None or module_id not in base.installed_module_ids:
                raise RuleViolation("not_installed", f"{module_id!r} is not in {base_id!r}")
            module_owner, before = _owner_health(state, holder_of(state, base_id), rules)
            base.installed_module_ids.remove(module_id)
            _keep_ratio(state, module_owner, before, rules)
        case InstallImplant(actor_id=actor_id, item_id=item_id, slot=slot, capacity=capacity):
            body = actor(state, actor_id)
            item = state.things.get(item_id)
            if item is None or item_id not in body.inventory:
                raise RuleViolation("not_held", f"{actor_id!r} does not carry {item_id!r}")
            if item.implant_slot is None:
                raise RuleViolation("not_an_implant", f"{item.name!r} is not an implant")
            if slot is not None and slot != item.implant_slot:
                raise RuleViolation("wrong_slot", f"{item.name!r} fits {item.implant_slot!r}")
            if any(item_id in ids for ids in body.implants.values()):
                raise RuleViolation("already_installed", f"{item.name!r} is implanted")
            if item_id in equipped_items(body):
                raise RuleViolation("item_equipped", f"unequip {item.name!r} first")
            if len(body.implants.get(item.implant_slot, [])) >= capacity:
                raise RuleViolation("slots_full", f"slot {item.implant_slot!r} is full")
            if body.inventory[item_id] > 1:
                raise RuleViolation("stacked", "split one piece off the stack first")
            before = max_health(body, character, external_modifiers(state, body))
            body.implants.setdefault(item.implant_slot, []).append(item_id)
            after = max_health(body, character, external_modifiers(state, body))
            preserve_health_ratio(body, before, after)
        case RemoveImplant(actor_id=actor_id, item_id=item_id):
            body = actor(state, actor_id)
            slot_of = next((s for s, ids in body.implants.items() if item_id in ids), None)
            if slot_of is None:
                raise RuleViolation("not_installed", f"{item_id!r} is not implanted")
            before = max_health(body, character, external_modifiers(state, body))
            body.implants[slot_of].remove(item_id)
            if not body.implants[slot_of]:
                del body.implants[slot_of]
            after = max_health(body, character, external_modifiers(state, body))
            preserve_health_ratio(body, before, after)
        case SpendNeed(actor_id=actor_id, bar_id=bar_id, amount=amount):
            target_actor = actor(state, actor_id)
            current = target_actor.need_bars.get(bar_id)
            if current is None:
                raise RuleViolation("unknown_need_bar", f"{actor_id!r} has no {bar_id!r}")
            if current < amount:
                raise RuleViolation("not_enough", f"{bar_id} {current:g} is less than {amount:g}")
            target_actor.need_bars[bar_id] = current - amount
        case LearnSpell(actor_id=actor_id, spell=spell):
            learner = actor(state, actor_id)
            _check_new_spell(learner, spell)
            if actor_id == state.player_id and rules.max_spells:
                if len(learner.spells) >= rules.max_spells:
                    raise RuleViolation("spell_limit", f"at most {rules.max_spells} spells")
            learner.spells.append(spell)
        case QueueSpell(actor_id=actor_id, spell=spell):
            learner = actor(state, actor_id)
            _check_new_spell(learner, spell)
            learner.pending_spells.append(spell)
        case SwapSpell(actor_id=actor_id, forget_spell_id=forget_id):
            learner = actor(state, actor_id)
            if not learner.pending_spells:
                raise RuleViolation("nothing_pending", "no spell waits")
            new, *rest = learner.pending_spells
            learner.pending_spells = rest
            if forget_id is not None:
                spells_left = [s for s in learner.spells if s.id != forget_id]
                if len(spells_left) == len(learner.spells):
                    raise _missing("spell", forget_id)
                learner.spells = [*spells_left, new]
        case RemoveSpell(actor_id=actor_id, spell_id=spell_id):
            caster = actor(state, actor_id)
            spells_left = [s for s in caster.spells if s.id != spell_id]
            if len(spells_left) == len(caster.spells):
                raise _missing("spell", spell_id)
            caster.spells = spells_left
        case EditSpell(actor_id=actor_id, spell_id=spell_id, text=text):
            caster = actor(state, actor_id)
            spot = next((i for i, s in enumerate(caster.spells) if s.id == spell_id), None)
            if spot is None:
                raise _missing("spell", spell_id)
            other_spells = {normalize(s.name) for i, s in enumerate(caster.spells) if i != spot}
            if normalize(text.name) in other_spells:
                raise RuleViolation("already_known", f"{caster.name} knows {text.name!r}")
            rewritten = Spell(id=spell_id, **text.model_dump())
            caster.spells = [rewritten if i == spot else s for i, s in enumerate(caster.spells)]
        case RemoveThing(thing_id=thing_id, count=count, holder=holder):
            items = held(state, holder)
            available = items.get(thing_id)
            if available is None:
                raise _missing("thing", thing_id)
            if count > available:
                raise RuleViolation("invalid_quantity", f"only {available} of {thing_id!r} held")
            if count < available:
                items[thing_id] = available - count
            else:
                del items[thing_id]
                del state.things[thing_id]
                if holder.kind == "actor":
                    owner = state.actors[holder.id]
                    unequip(owner, thing_id)
                    owner.implants = {
                        slot: [i for i in ids if i != thing_id]
                        for slot, ids in owner.implants.items()
                    }
        case ChangeHealth(actor_id=actor_id, delta=delta):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is dead")
            change_health(target_actor, character, delta, external_modifiers(state, target_actor))
            if target_actor.health <= 0:
                _die(state, target_actor)
        case AddStatusEffect(actor_id=actor_id, effect=effect):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is dead")
            if any(e.id == effect.id for e in target_actor.status_effects):
                raise RuleViolation("duplicate_id", f"{actor_id} already has {effect.id!r}")
            add_status_effect(
                target_actor,
                character,
                effect,
                external_modifiers(state, target_actor),
            )
        case EditStatusEffect(actor_id=actor_id, effect_id=effect_id, text=text):
            target_actor = actor(state, actor_id)
            if not any(e.id == effect_id for e in target_actor.status_effects):
                raise _missing("status effect", effect_id)
            target_actor.status_effects = [
                e.model_copy(update=text.model_dump()) if e.id == effect_id else e
                for e in target_actor.status_effects
            ]
        case RemoveStatusEffect(actor_id=actor_id, effect_id=effect_id):
            target_actor = actor(state, actor_id)
            mods = external_modifiers(state, target_actor)
            if not remove_status_effect(target_actor, character, effect_id, mods):
                raise _missing("status effect", effect_id)
        case ChangeNeed(actor_id=actor_id, bar_id=bar_id, direction=d, magnitude=m):
            target_actor = actor(state, actor_id)
            party = in_party(state, actor_id)
            apply_need_change(
                target_actor,
                default_need_bars(),
                bar_id,
                d,
                m,
                in_party=party,
                was_in_party=target_actor.was_ever_in_party,
            )
        case ChangeCurrency(actor_id=actor_id, delta=delta):
            target_actor = actor(state, actor_id)
            target_actor.currency = adjust_currency(target_actor.currency, delta)
        case AwardXp(actor_id=actor_id, amount=amount, capped=capped):
            target_actor = actor(state, actor_id)
            others = list(state.actors.values())
            mods_by_actor = {a.id: external_modifiers(state, a) for a in others}
            award_experience(
                target_actor,
                character,
                amount,
                party=others,
                modifiers=mods_by_actor,
                capped=capped,
            )
        case AddSkill(skill=skill):
            if SkillRegistry(skills=state.skills).find(skill.label) or skill.id in state.skills:
                raise RuleViolation("skill_exists", f"skill {skill.label!r} exists")
            state.skills[skill.id] = skill
        case SetCondition(actor_id=actor_id, outcome=outcome):
            target_actor = actor(state, actor_id)
            if target_actor.is_dead:
                raise RuleViolation("actor_dead", f"{actor_id} is already dead")
            if outcome == "incapacitated":
                incapacitate(target_actor)
            else:
                if target_actor.location_id is None and target_actor.inventory:
                    raise RuleViolation("no_location", f"{actor_id} has nowhere to drop items")
                _die(state, target_actor)
        case CountDownCorpses():
            for a in state.actors.values():
                if finalize_turn(a) and a.location_id is not None:
                    a.previous_location_id, a.location_id = a.location_id, None
        case Equip(actor_id=actor_id, item_id=item_id, slot=slot):
            target_actor = actor(state, actor_id)
            gear_slot = state.things[item_id].gear_slot if item_id in state.things else None
            if gear_slot is None:
                raise RuleViolation("not_equippable", f"{item_id!r} cannot be equipped")
            before = max_health(target_actor, character, external_modifiers(state, target_actor))
            equip(target_actor, item_id, gear_slot, slot)
            after = max_health(target_actor, character, external_modifiers(state, target_actor))
            preserve_health_ratio(target_actor, before, after)
        case Unequip(actor_id=actor_id, item_id=item_id):
            target_actor = actor(state, actor_id)
            before = max_health(target_actor, character, external_modifiers(state, target_actor))
            if not unequip(target_actor, item_id):
                raise RuleViolation("not_equipped", f"{item_id!r} is not equipped")
            after = max_health(target_actor, character, external_modifiers(state, target_actor))
            preserve_health_ratio(target_actor, before, after)
        case AddActor(actor=new_actor):
            _new(state.actors, new_actor.id, "actor")
            state.actors[new_actor.id] = new_actor
        case MoveActor(actor_id=actor_id, location_id=location_id):
            target_actor = actor(state, actor_id)
            if location_id is not None and location_id not in state.locations:
                raise _missing("location", location_id)
            if target_actor.location_id != location_id:
                target_actor.previous_location_id = target_actor.location_id
                target_actor.location_id = location_id
                target_actor.journey = None  # the story moved them: plans start over
            player = state.actors[state.player_id]
            if location_id != player.location_id and actor_id in player.party_member_ids:
                player.party_member_ids.remove(actor_id)
        case AddLocation(location=location):
            _new(state.locations, location.id, "location")
            state.locations[location.id] = location
        case AddExit(exit=exit):
            _new(state.exits, exit.id, "exit")
            if any(
                (e.from_location_id, e.to_location_id)
                == (exit.from_location_id, exit.to_location_id)
                for e in state.exits.values()
            ):
                raise RuleViolation("duplicate_exit", f"an exit to {exit.to_location_id!r} exists")
            state.exits[exit.id] = exit
        case RemoveExit(exit_id=exit_id):
            if state.exits.pop(exit_id, None) is None:
                raise _missing("exit", exit_id)
        case UpdateLocation(location=location):
            if location.id not in state.locations:
                raise _missing("location", location.id)
            state.locations[location.id] = location
        case AddRegion(region=region):
            _new(state.regions, region.id, "region")
            state.regions[region.id] = region
            update_weather({region.id: region}, state.calendar, state.time, state.rng)
        case AddRegionStub(stub=stub):
            _new(state.region_stubs, stub.id, "region stub")
            _new(state.regions, stub.id, "region")
            state.region_stubs[stub.id] = stub
        case RemoveLocation(location_id=location_id):
            _remove_location(state, location_id)
        case RemoveRegionStub(stub_id=stub_id):
            if state.region_stubs.pop(stub_id, None) is None:
                raise _missing("region stub", stub_id)
        case VisitLocation(location_id=location_id, mode=mode):
            if location_id not in state.locations:
                raise _missing("location", location_id)
            away = living.while_away(state, location_id, rules.while_away)
            away = away if mode == "arrive" else None
            if away is not None:
                state.history.append(
                    HistoryEntry(
                        id=f"h-while-away-{len(state.history) + 1}",
                        role="system",
                        kind="while-away",
                        content=away.model_dump_json(),
                        location_id=location_id,
                        time=state.time,
                    )
                )
            visited = state.locations[location_id]
            visited.visited, visited.last_visited = True, state.time
            if mode != "teleport":
                living.sight(state)
        case SetCalendar(calendar=calendar):
            seasons = {normalize(s.name) for s in calendar.seasons}
            for region in state.regions.values():
                weather = region.weather.seasons
                lost = [s.season for s in weather if normalize(s.season) not in seasons]
                if lost:
                    raise RuleViolation("calendar_incompatible", f"{region.id}: no season {lost}")
            for a in state.actors.values():
                if a.routine and any(i >= len(calendar.seasons) for i in a.routine.seasons):
                    raise RuleViolation("calendar_incompatible", f"{a.id}: routine season")
            state.calendar = calendar
            update_weather(state.regions, calendar, state.time, state.rng)
        case SetFavorite(location_id=location_id, favorite=favorite):
            if location_id not in state.locations:
                raise _missing("location", location_id)
            state.locations[location_id].favorite = favorite
        case AddHistory(entry=entry):
            if any(h.id == entry.id for h in state.history):
                raise RuleViolation("duplicate_id", f"history entry {entry.id!r} exists")
            state.history.append(entry)
        case AdvanceTime(minutes=minutes):
            started, state.time = state.time, state.time.plus(minutes)
            update_weather(state.regions, state.calendar, state.time, state.rng)
            _record_arrivals(state, vehicles.arrive_due(state))
            _record_moves(state, living.tick(state, started, state.time))
            needs = default_need_bars()
            for a in state.actors.values():
                if not a.is_dead:
                    party = in_party(state, a.id)
                    advance_time(
                        a,
                        character,
                        needs,
                        minutes,
                        in_party=party,
                        was_in_party=a.was_ever_in_party,
                        modifiers=external_modifiers(state, a),
                    )
                    if a.health <= 0:  # a health tick (poison, bleeding) ran out
                        _die(state, a)
        case UpdateThing(thing=thing):
            if thing.id not in state.things:
                raise _missing("thing", thing.id)
            state.things[thing.id] = thing
        case AddScheduledEvent(event=event):
            _new(state.scheduled_events, event.id, "scheduled event")
            if event.due.total_minutes <= state.time.total_minutes:
                raise RuleViolation("not_in_future", "a scheduled event must be in the future")
            state.scheduled_events[event.id] = event
        case SettleScheduledEvent(event_id=event_id, outcome=outcome, max_failures=limit):
            found_event = state.scheduled_events.get(event_id)
            if found_event is None:
                raise _missing("scheduled event", event_id)
            if found_event.status is not EventStatus.PENDING:
                raise RuleViolation("already_settled", f"{event_id!r} is {found_event.status}")
            if outcome == "failed":
                found_event.failures += 1
                if found_event.failures < limit:
                    return
            found_event.status = (
                EventStatus.RESOLVED if outcome == "resolved" else EventStatus.SKIPPED
            )
            found_event.resolved = state.time
            found_event.resolution_summary = command.summary
            found_event.player_prose = command.player_prose
        case UseRandomEventSeed(kind=kind, id=owner_id, seed=seed):
            seed_owner = (state.locations if kind == "location" else state.regions).get(owner_id)
            if seed_owner is None:
                raise _missing(kind, owner_id)
            if seed not in seed_owner.random_events:
                raise _missing("random event seed", seed[:40])
            seed_owner.random_events.remove(seed)
        case SetCombat(in_combat=value):
            state.in_combat = value
            if not value:
                state.combat = None
        case SetInitiative(combat=combat):
            state.combat = combat
            state.in_combat = state.in_combat or combat is not None
        case ChangeDisposition(actor_id=actor_id, target_id=target_id, kind=kind, direction=d):
            target_actor = actor(state, actor_id)
            actor(state, target_id)
            dispositions.change(target_actor, target_id, kind, dispositions.Direction(d))
        case Befriend(actor_id=actor_id):
            dispositions.befriend(actor(state, actor_id), state.player_id)
        case SetRelationship(actor_id=actor_id, target_id=target_id, label=text):
            npc_from, npc_to = actor(state, actor_id), actor(state, target_id)
            if not npc_from.is_npc or not npc_to.is_npc or npc_from.id == npc_to.id:
                raise RuleViolation("invalid_action", "relationships are between two NPCs")
            if text is None:
                npc_from.relationships.pop(target_id, None)
            else:
                npc_from.relationships[target_id] = text
        case ChangeStanding(faction_id=faction_id, delta=delta):
            if faction_id not in state.factions:
                raise _missing("faction", faction_id)
            standings = state.actors[state.player_id].faction_standings
            standings[faction_id] = standings.get(faction_id, 0) + delta
        case SetPartyMember(actor_id=actor_id, member=member):
            npc = actor(state, actor_id)
            player = state.actors[state.player_id]
            if member:
                if not npc.is_npc or npc.is_dead or npc.location_id != player.location_id:
                    raise RuleViolation("invalid_action", f"{actor_id!r} cannot join the party")
                if actor_id in player.party_member_ids:
                    raise RuleViolation("already_member", f"{actor_id!r} is in the party")
                player.party_member_ids.append(actor_id)
                npc.was_ever_in_party = True
            else:
                if actor_id not in player.party_member_ids:
                    raise RuleViolation("not_member", f"{actor_id!r} is not in the party")
                player.party_member_ids.remove(actor_id)
        case AddFaction(faction=faction):
            _new(state.factions, faction.id, "faction")
            state.factions[faction.id] = faction
        case UpdateFaction(faction=faction):
            if faction.id not in state.factions:
                raise _missing("faction", faction.id)
            state.factions[faction.id] = faction
        case RemoveFaction(faction_id=faction_id):
            if state.factions.pop(faction_id, None) is None:
                raise _missing("faction", faction_id)
        case AddMemory(actor_id=actor_id, memory=memory, keep=keep):
            memories = actor(state, actor_id).important_memories
            memories.append(memory)
            del memories[: max(0, len(memories) - keep)]
        case SetBarterSession(session=session):
            actor(state, session.npc_id)
            state.barter_sessions[session.id] = session
        case EndBarterSession(session_id=session_id):
            if state.barter_sessions.pop(session_id, None) is None:
                raise _missing("barter session", session_id)
        case SetTradeState(actor_id=actor_id, refused_until=until, stock_updated=updated):
            trader = actor(state, actor_id)
            trader.trade_refused_until, trader.barter_stock_updated = until, updated
        case OffscreenUpdate(actor_id=actor_id, goals=goals, errand=errand):
            npc = actor(state, actor_id)
            if not npc.is_npc:
                raise RuleViolation("not_an_npc", f"{actor_id!r} is the player")
            if goals is not None:
                npc.personality.goals = list(goals)[:4]
            if errand is not None:
                npc.journey = errand
            npc.last_offscreen = state.time
        case CheckOffscreen():
            state.offscreen_checked = state.time
        case AddSceneSummary(scene=scene):
            ids = [h.id for h in state.history]
            if scene.start_entry_id not in ids or scene.end_entry_id not in ids:
                raise _missing("history entry", scene.end_entry_id)
            start = ids.index(state.scenes[-1].end_entry_id) + 1 if state.scenes else 0
            if ids.index(scene.start_entry_id) != start or ids.index(scene.end_entry_id) < start:
                raise RuleViolation("not_contiguous", "a scene continues the previous one")
            state.scenes.append(scene)
        case SetGuidance(text=text):
            state.player_guidance = text
        case SetShortDescription(kind=kind, id=entity_id, text=text):
            entity: Actor | Location | Thing | None = (
                state.actors.get(entity_id)
                if kind == "actor"
                else state.locations.get(entity_id)
                if kind == "location"
                else state.things.get(entity_id)
            )
            if entity is None:
                raise _missing(kind, entity_id)
            if entity.short_description:
                raise RuleViolation("already_described", f"{entity_id!r} has a short description")
            entity.short_description = text
        case SetAbilityOptions(actor_id=actor_id, level=level, options=options):
            actor(state, actor_id).pending_abilities[level] = list(options)
        case ChooseAbilities(actor_id=actor_id, level=level, selected=picked, declined=refused):
            abilities.choose(
                actor(state, actor_id),
                command.required,
                command.options_per_level,
                level,
                picked,
                refused,
                command.forgotten,
                command.limit,
                command.forget,
                command.schedule,
            )
        case AddAbility(actor_id=actor_id, ability=added):
            limit = rules.max_abilities if actor_id == state.player_id else 0
            abilities.add(actor(state, actor_id), added, limit)
        case ForgetAbility(actor_id=actor_id, name=name):
            abilities.forget_one(actor(state, actor_id), name)
        case GrantAbilities(actor_id=actor_id, abilities=granted, required=required):
            owner = actor(state, actor_id)
            names = [normalize(a.name) for a in [*owner.abilities, *granted]]
            if len(set(names)) != len(names):
                raise RuleViolation("duplicate", "ability names must be unique")
            if len(owner.abilities) + len(granted) > required * owner.level:
                raise RuleViolation("wrong_count", f"at most {required} abilities per level")
            owner.abilities += granted
        case IncreaseAttribute(actor_id=actor_id, attribute_id=attribute_id):
            target_actor = actor(state, actor_id)
            set_attribute(
                target_actor,
                character,
                SkillRegistry(skills=state.skills),
                attribute_id,
                target_actor.attributes.get(attribute_id, ATTRIBUTE_BASELINE) + 1,
                external_modifiers(state, target_actor),
            )
        case IncreaseSkill(actor_id=actor_id, skill_id=skill_id, amount=amount):
            registry = SkillRegistry(skills=state.skills)
            increase_skill(actor(state, actor_id), character, registry, skill_id, amount)
        case RaiseAttributes(actor_id=actor_id, from_level=from_level, points=points):
            target_actor = actor(state, actor_id)
            registry = SkillRegistry(skills=state.skills)
            growth = attribute_growth(target_actor, character, registry, from_level)
            if any(v < 1 for v in points.values()) or sum(points.values()) != growth:
                raise RuleViolation("not_enough_points", f"spend exactly {growth} points")
            ceiling = point_pools(target_actor, character, registry).max_attribute
            old_max = max_health(target_actor, character, external_modifiers(state, target_actor))
            for attribute, extra in points.items():
                rated = target_actor.attributes.get(attribute)
                if rated is None or rated + extra > ceiling:
                    raise RuleViolation("attribute_out_of_range", f"{attribute!r}")
                target_actor.attributes[attribute] = rated + extra
            new_max = max_health(target_actor, character, external_modifiers(state, target_actor))
            reconcile_health(target_actor, old_max, new_max)
        case AddQuest(quest=quest):
            _new(state.quests, quest.id, "quest")
            state.quests[quest.id] = quest
        case AddQuestOffer(quest=quest):
            _new({*state.quests, *state.quest_offers}, quest.id, "quest")
            state.quest_offers[quest.id] = quest
        case AnswerQuestOffer(quest_id=quest_id, accept=accept):
            offer = state.quest_offers.pop(quest_id, None)
            if offer is None:
                raise _missing("quest offer", quest_id)
            if accept:
                _new(state.quests, quest_id, "quest")
                state.quests[quest_id] = offer
        case ClaimQuestReward(quest_id=quest_id):
            claimed = state.quests.get(quest_id)
            if claimed is None:
                raise _missing("quest", quest_id)
            if not claimed.completed or claimed.reward_claimed:
                raise RuleViolation("reward_not_due", f"no reward due for {quest_id!r}")
            claimed.reward_claimed = True
        case AdjustDisposition(actor_id=actor_id, target_id=target_id, kind=kind, delta=delta):
            dispositions.adjust(actor(state, actor_id), target_id, kind, delta)
        case SetQuestPaused(quest_id=quest_id, paused=paused):
            if quest_id not in state.quests:
                raise _missing("quest", quest_id)
            state.quests[quest_id].paused = paused
        case RemoveQuest(quest_id=quest_id):
            if state.quests.pop(quest_id, None) is None:
                raise _missing("quest", quest_id)
        case SetTracker(tracker=tracker):
            state.trackers[tracker.id] = tracker
        case RemoveTracker(tracker_id=tracker_id):
            if state.trackers.pop(tracker_id, None) is None:
                raise _missing("tracker", tracker_id)
        case CompleteObjective(quest_id=quest_id, objective_id=objective_id):
            found = state.quests.get(quest_id)
            if found is None:
                raise _missing("quest", quest_id)
            objective = next((o for o in found.objectives if o.id == objective_id), None)
            if objective is None:
                raise _missing("objective", objective_id)
            if objective.completed:
                raise RuleViolation("already_completed", f"{objective_id!r} is already done")
            objective.completed = True
            found.completed = all(o.completed for o in found.objectives if not o.optional)
        case Revive(actor_id=actor_id):
            target_actor = actor(state, actor_id)
            revive(target_actor)
            target_actor.health = max_health(
                target_actor, character, external_modifiers(state, target_actor)
            )
        case SetLevel(actor_id=actor_id, level=level):
            target_actor = actor(state, actor_id)
            set_level(target_actor, character, level, external_modifiers(state, target_actor))
        case SetNeed(actor_id=actor_id, bar_id=bar_id, value=value):
            target_actor = actor(state, actor_id)
            bar = default_need_bars().bars.get(bar_id)
            if bar is None or bar_id not in target_actor.need_bars:
                raise _missing("need bar", bar_id)
            target_actor.need_bars[bar_id] = min(bar.max, max(bar.min, value))
        case SetLastSeen(actor_id=actor_id, sighting=sighting):
            if sighting and sighting.location_id not in state.locations:
                raise _missing("location", sighting.location_id)
            actor(state, actor_id).last_seen = sighting
        case ResetSkills(actor_id=actor_id):
            target_actor = actor(state, actor_id)
            target_actor.skills = dict.fromkeys(target_actor.skills, SKILL_BASELINE)
        case ResetAttributes(actor_id=actor_id):
            target_actor = actor(state, actor_id)
            old_max = max_health(target_actor, character, external_modifiers(state, target_actor))
            target_actor.attributes = dict.fromkeys(target_actor.attributes, ATTRIBUTE_BASELINE)
            reconcile_health(
                target_actor,
                old_max,
                max_health(target_actor, character, external_modifiers(state, target_actor)),
            )
        case ForgetSpells(actor_id=actor_id):
            caster = actor(state, actor_id)
            caster.spells, caster.pending_spells = [], []
        case ForgetAbilities(actor_id=actor_id):
            target_actor = actor(state, actor_id)
            target_actor.abilities = []
            target_actor.pending_abilities = {}
        case EditAbility(actor_id=actor_id, name=name, ability=changed):
            abilities.edit(actor(state, actor_id), name, changed)
        case SetRules(rules=new_rules):
            state.rules = new_rules
        case SetLorebook(lorebook=book):
            state.lorebooks[book.id] = book
        case RemoveLorebook(lorebook_id=book_id):
            if state.lorebooks.pop(book_id, None) is None:
                raise _missing("lorebook", book_id)
        case NoteMystery(box_id=box_id, name=name, text=text, thread=thread, resolved=resolved):
            mysteries.note(
                state,
                box_id=box_id,
                name=name,
                text=text,
                thread=thread,
                resolved=resolved,
                max_threads=rules.max_mystery_threads,
                per_thread=rules.max_open_mysteries,
            )
        case SetPlot(plot=plot):
            state.plot = plot
        case MarkMysteriesChecked(turn=turn):
            state.mysteries_checked = turn
        case UpdateRegion(region=region):
            if region.id not in state.regions:
                raise _missing("region", region.id)
            state.regions[region.id] = region
        case SetImage(kind=kind, id=entity_id, image_id=image_id):
            entities: dict[str, Mapping[str, Actor | Location | Thing | Faction | Exit]] = {
                "actor": state.actors,
                "location": state.locations,
                "thing": state.things,
                "faction": state.factions,
                "exit": state.exits,
            }
            found_entity = entities[kind].get(entity_id)
            if found_entity is None:
                raise _missing(kind, entity_id)
            found_entity.image_id = image_id
        case UpdateActor(actor=new_actor):
            old = actor(state, new_actor.id)
            kept = ("inventory", "trade_inventory", "gear", "implants", "location_id", "journey")
            if any(getattr(old, f) != getattr(new_actor, f) for f in kept):
                raise RuleViolation("invalid_action", "items and position change elsewhere")
            state.actors[new_actor.id] = new_actor
        case DepartVehicle(vehicle_id=vehicle_id, destination_id=destination_id, minutes=minutes):
            vehicles.depart(state, vehicle_id, destination_id, minutes)
        case SetHidden(actor_id=actor_id, hidden=hidden):
            target_actor = actor(state, actor_id)
            if hidden and (target_actor.is_dead or not target_actor.is_npc):
                raise RuleViolation("cannot_hide", f"{actor_id!r} cannot be hidden")
            target_actor.hidden_from_player = hidden
        case CheckHidden(seen_before=seen_before):
            for npc in hidden_here(state):
                if (
                    npc.id not in seen_before
                    and contest(state, rules, npc, npc_hides=False).degree.success
                ):
                    npc.hidden_from_player = False
                    _note(state, "npc-noticed", npc.name)
        case TryToHide(actor_id=actor_id):
            target_actor = actor(state, actor_id)
            here = state.actors[state.player_id].location_id
            if not target_actor.is_npc or target_actor.is_dead or target_actor.location_id != here:
                raise RuleViolation("cannot_hide", f"{actor_id!r} cannot hide here")
            if target_actor.hidden_from_player:
                raise RuleViolation("already_hidden", f"{actor_id!r} is hidden")
            if contest(state, rules, target_actor, npc_hides=True).degree.success:
                target_actor.hidden_from_player = True
