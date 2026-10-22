"""Output of the change-extraction prompt: `ProposedChange`s (FP-012; legacy
`prompts/_includes/events-xml-schema.njk`, XML → JSON per ADR-04).

Format only: entities are referenced by the ids shown in the game state, amounts are English
magnitude keys, durations whole minutes (TI-15). `app/ai/proposals.py` checks references and
rule bounds and turns each proposal into domain commands.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.needs import Direction, Magnitude
from app.domain.fields import Count, Label, Minutes, Name, Text
from app.domain.ids import Id
from app.domain.items.thing import ThingKind
from app.domain.world.time import GameTime


class _Change(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ItemAppear(_Change):
    """New things appear: in the scene, or directly in an actor's inventory."""

    type: Literal["item_appear"]
    name: Name
    description: Text = ""
    kind: ThingKind = ThingKind.ITEM
    quantity: Count = 1
    actor_id: Id | None = Field(None, description="Receiving actor; null = the current location.")


class PickUp(_Change):
    type: Literal["pick_up"]
    actor_id: Id
    thing_id: Id
    quantity: Count = 1


class Drop(_Change):
    type: Literal["drop"]
    actor_id: Id
    thing_id: Id
    quantity: Count = 1


class Transfer(_Change):
    type: Literal["transfer"]
    from_actor_id: Id
    to_actor_id: Id
    thing_id: Id
    quantity: Count = 1


class Consume(_Change):
    """Used up, eaten, destroyed (from whoever holds it)."""

    type: Literal["consume"]
    thing_id: Id
    quantity: Count = 1


class Damage(_Change):
    """Environmental or status damage (legacy `environmentalStatusDamage`)."""

    type: Literal["damage"]
    actor_id: Id
    severity: Literal["low", "medium", "high"]
    reason: Label = ""


class Heal(_Change):
    type: Literal["heal"]
    actor_id: Id
    magnitude: Literal["small", "medium", "large", "all"]
    reason: Label = ""


class StatusGained(_Change):
    type: Literal["status_gained"]
    actor_id: Id
    name: Name
    description: Text = ""
    minutes: Minutes | None = Field(None, description="Whole minutes; null = until removed.")


class StatusLost(_Change):
    type: Literal["status_lost"]
    actor_id: Id
    effect_id: Id


class NeedChange(_Change):
    type: Literal["need"]
    actor_id: Id
    bar_id: Id
    direction: Direction
    magnitude: Magnitude


class Currency(_Change):
    """The player gains (positive) or pays (negative) currency."""

    type: Literal["currency"]
    amount: int


class Experience(_Change):
    """XP for the player's own accomplishment, before level scaling."""

    type: Literal["xp"]
    amount: int = Field(ge=1)
    reason: Label = ""


class ItemUsed(_Change):
    """An item is used on, eaten or drunk by a living character (legacy `itemIngest`,
    `itemInflict`); its effects on the target apply. Report a used-up item with `consume`."""

    type: Literal["item_used"]
    thing_id: Id
    target_actor_id: Id


class DefeatedEnemy(_Change):
    """The player defeated this enemy (not merely hurt, delayed or escaped from)."""

    type: Literal["defeated_enemy"]
    actor_id: Id


class Condition(_Change):
    """A character dies or becomes incapacitated (unconscious, disabled, beaten)."""

    type: Literal["condition"]
    actor_id: Id
    outcome: Literal["dead", "incapacitated"]


class NewSkill(_Change):
    """A skill the game does not know yet (it appears in the action or the story)."""

    type: Literal["new_skill"]
    name: Name
    description: Text = ""
    attribute: Id | None = Field(None, description="Related attribute id, e.g. dexterity.")


class NpcAppear(_Change):
    """A new, physically present character that is not in the game state yet."""

    type: Literal["npc_appear"]
    name: Name
    aliases: list[Name] = Field(default=[], max_length=3, description="Short name forms.")
    description: Text = ""
    short_description: Text = ""
    is_hostile: bool = False


class NpcArrival(_Change):
    type: Literal["npc_arrival"]
    actor_id: Id


class NpcDeparture(_Change):
    type: Literal["npc_departure"]
    actor_id: Id
    location_id: Id | None = Field(None, description="Known destination; null = elsewhere.")


class PlayerMoved(_Change):
    """The story takes the player to another known place without choosing an exit: carried
    off, dragged along, captured, swept away, teleported. Not for travel the player sets out on."""

    type: Literal["player_moved"]
    location_id: Id = Field(description="Id of the known place the player ends up in.")
    companion_ids: list[Id] = Field(
        default=[],
        max_length=10,
        description="Characters here who end up there too, e.g. captors or party members.",
    )


class NewExit(_Change):
    """A route from the current location: to a known location, or to a new place."""

    type: Literal["new_exit"]
    name: Name = Field(description="Name of the destination.")
    description: Text = ""
    travel_minutes: Minutes
    to_location_id: Id | None = Field(None, description="Known destination; null = new place.")


DispositionKind = Literal["platonic", "romantic", "lust", "respect", "comfort_fear", "trust"]


class ReputationReward(_Change):
    faction_id: Id
    amount: int = Field(ge=-50, le=50)


class DispositionReward(_Change):
    actor_id: Id
    kind: DispositionKind
    intensity: int = Field(ge=-10, le=10, description="-10 (betrayal) .. 10 (lifelong gratitude).")


class QuestReceived(_Change):
    """A quest is offered to the player; the player accepts or declines it."""

    type: Literal["quest_received"]
    name: Name
    description: Text = ""
    giver_id: Id | None = None
    objectives: list[Text] = Field(min_length=1, max_length=10)
    secret_notes: Text = Field("", description="Game-master notes the player does not see.")
    reward_currency: int = Field(0, ge=0)
    reward_xp: int = Field(0, ge=0)
    reward_items: list[Name] = Field(default=[], max_length=5)
    reward_reputation: list[ReputationReward] = Field(default=[], max_length=5)
    reward_dispositions: list[DispositionReward] = Field(default=[], max_length=5)


class TrackerChange(_Change):
    """Add, update or remove a long-term tracker (deadline, progress, status). Values by
    kind: countdown `minutes` until the deadline; count `value`; progress `value` of `total`;
    percentage `value` 0-100; text `text` (4 words or fewer). A task with a time limit (three
    days to save someone) gets a countdown named exactly like its quest; most quests have none."""

    type: Literal["tracker"]
    action: Literal["add", "update", "remove"]
    tracker_id: Id | None = Field(None, description="Existing tracker (update, remove).")
    name: Name | None = Field(None, description="New tracker's name (add).")
    kind: Literal["countdown", "count", "progress", "percentage", "text"] | None = None
    value: float | None = None
    total: float | None = Field(None, gt=0)
    text: Label | None = None
    minutes: Minutes | None = None
    hidden_from_player: bool | None = None
    description: Text | None = None
    note: Text | None = None


class Description(_Change):
    """A thing or the location itself changes visibly (broken, painted, flooded)."""

    type: Literal["description"]
    target_id: Id = Field(description="Id of a thing here or of the location.")
    description: Text = Field(description="The full new description.")


class VehicleDeparts(_Change):
    """The vehicle the player is aboard, or one docked here, sets off for a destination."""

    type: Literal["vehicle_departs"]
    vehicle_id: Id = Field(description="Id of the vehicle (a location).")
    destination_id: Id = Field(description="Id of one of its destinations.")
    travel_minutes: Minutes = Field(description="How long the trip takes.")


class DangerLevel(_Change):
    """The location's lasting danger changes: 1 (settled) to 5 (overrun)."""

    type: Literal["danger_level"]
    level: int = Field(ge=1, le=5)


class Hide(_Change):
    """A character here tries to hide from the player; the game rolls whether it works."""

    type: Literal["hide"]
    actor_id: Id


class Mystery(_Change):
    """A significant unresolved mystery (hidden truth, secret motive, offscreen actor,
    conspiracy) is introduced, advanced or resolved. A private note for later scenes: the
    player never sees it. Not for every open question or flavor detail."""

    type: Literal["mystery"]
    box_id: Id | None = Field(None, description="Id of a mystery to update; null = new.")
    name: Name = Field(description="Short stable name of the mystery.")
    text: Text = Field(description="The hidden truth behind it, as far as it is decided.")
    thread: Name | None = Field(
        None, description="Exact name of its mystery thread; null = a new thread."
    )
    resolved: bool = False


class ScheduleEvent(_Change):
    """Something that will happen later at a location: a meeting, a delivery, an attack.
    Give exactly one of `in_minutes` (from now) and `at`."""

    type: Literal["schedule_event"]
    event: Text = Field(description="What will happen, for the game master.")
    location_id: Id
    in_minutes: Minutes | None = Field(None, ge=1)
    at: GameTime | None = Field(None, description="Absolute game time {day_index, minute}.")


class Combat(_Change):
    """Combat starts (someone is about to fight the player or the party) or is over."""

    type: Literal["combat"]
    state: Literal["started", "ended"]


class DispositionChange(_Change):
    """How an NPC feels about the player changes by one step on one axis (see the
    disposition types in the game state)."""

    type: Literal["disposition"]
    actor_id: Id
    kind: DispositionKind
    direction: Direction
    reason: Label = ""


class HostileToFriendly(_Change):
    """A hostile character stops being hostile toward the player."""

    type: Literal["hostile_to_friendly"]
    actor_id: Id


class Relationship(_Change):
    """How one NPC sees another NPC now (directed; the other side is unchanged)."""

    type: Literal["relationship"]
    actor_id: Id
    target_id: Id
    label: Text = Field(description="Short phrase in the campaign language, e.g. 'trusts him'.")


class FactionReputation(_Change):
    """The player's reputation with a faction changes; only counts when the faction saw it."""

    type: Literal["faction_reputation"]
    faction_id: Id
    direction: Direction
    size: Literal["small", "large"]
    reason: Label = ""


class Party(_Change):
    """A character joins or leaves the player's party."""

    type: Literal["party"]
    actor_id: Id
    action: Literal["join", "leave"]


class ModuleInstalled(_Change):
    """A module item is fitted into a free slot of an equippable item (both carried)."""

    type: Literal["module_installed"]
    actor_id: Id
    base_id: Id
    module_id: Id


class ModuleRemoved(_Change):
    type: Literal["module_removed"]
    actor_id: Id
    base_id: Id
    module_id: Id


class ImplantInstalled(_Change):
    """An implant item from the actor's inventory goes into its body slot."""

    type: Literal["implant_installed"]
    actor_id: Id
    item_id: Id


class ImplantRemoved(_Change):
    type: Literal["implant_removed"]
    actor_id: Id
    item_id: Id


class SpellLearned(_Change):
    """A character learns a new spell (from a teacher, a book, a revelation). It has no level of
    its own: it grows with the caster."""

    type: Literal["spell_learned"]
    actor_id: Id
    name: Name
    description: Text = Field(min_length=1)
    mana_usage: Literal["low", "medium", "high"]
    effect_summary: Text = Field(min_length=1, description="What the spell does, briefly.")


class ObjectiveCompleted(_Change):
    type: Literal["objective_completed"]
    quest_id: Id
    objective_id: Id


ProposedChange = Annotated[
    ItemAppear
    | PickUp
    | Drop
    | Transfer
    | Consume
    | Damage
    | Heal
    | StatusGained
    | StatusLost
    | NeedChange
    | Currency
    | Experience
    | ItemUsed
    | DefeatedEnemy
    | Condition
    | NewSkill
    | NpcAppear
    | NpcArrival
    | NpcDeparture
    | PlayerMoved
    | NewExit
    | QuestReceived
    | ObjectiveCompleted
    | Description
    | ScheduleEvent
    | Combat
    | DispositionChange
    | HostileToFriendly
    | Relationship
    | FactionReputation
    | Party
    | ModuleInstalled
    | ModuleRemoved
    | ImplantInstalled
    | ImplantRemoved
    | SpellLearned
    | TrackerChange
    | VehicleDeparts
    | DangerLevel
    | Hide
    | Mystery,
    Field(discriminator="type"),
]


class TimePassed(_Change):
    """Not part of `ChangeList`: the duration comes from the intent (one source of time)."""

    type: Literal["time_passed"]
    minutes: Minutes


# Everything `app/ai/proposals.py` accepts: the AI's changes plus the intent's duration.
AnyChange = Annotated[ProposedChange | TimePassed, Field(discriminator="type")]


class ChangeList(_Change):
    """Every change the narration describes, in chronological order. Time is not listed: it
    comes from the action's duration."""

    changes: list[ProposedChange] = Field(default=[], max_length=50)


class GameMasterAnswer(ChangeList):
    """FP-010: the answer to a game master prompt (prefixes `@`, `@@`, `@@@`) and the changes it
    asks for; they are validated like a turn's."""

    reply: Text = Field(description="A brief answer to the game master.")
