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


class NewExit(_Change):
    """A route from the current location: to a known location, or to a new place."""

    type: Literal["new_exit"]
    name: Name = Field(description="Name of the destination.")
    description: Text = ""
    travel_minutes: Minutes
    to_location_id: Id | None = Field(None, description="Known destination; null = new place.")


class QuestReceived(_Change):
    type: Literal["quest_received"]
    name: Name
    description: Text = ""
    giver_id: Id | None = None
    objectives: list[Text] = Field(min_length=1, max_length=10)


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
    | NewExit
    | QuestReceived
    | ObjectiveCompleted,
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
