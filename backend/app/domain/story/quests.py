"""Quests (FP-090). Source: `Quest.js` (`toJSON`, `QuestObjective.toJSON`).

Legacy nested quests inside the player record and indexed them by name (BUG-13); here
they live in `GameState.quests`, keyed by a unique id.
"""

from pydantic import BaseModel, Field

from app.domain.fields import Name, Text
from app.domain.ids import Id


class Objective(BaseModel):
    id: Id
    description: Text = Field(min_length=1)
    optional: bool = False
    completed: bool = False


class DispositionChange(BaseModel):
    type: Id  # a disposition type from defs/dispositions.yaml
    intensity: int
    reason: Text = ""


class DispositionReward(BaseModel):
    actor_id: Id
    changes: list[DispositionChange] = []


class QuestRewards(BaseModel):
    currency: int = Field(0, ge=0)
    xp: int = Field(0, ge=0)
    items: list[Text] = []  # item descriptions; generated when the reward is claimed
    faction_reputation: dict[Id, int] = {}
    dispositions: list[DispositionReward] = []


class Quest(BaseModel):
    id: Id
    name: Name
    description: Text = ""
    giver_id: Id | None = None
    objectives: list[Objective] = []
    rewards: QuestRewards = QuestRewards()
    secret_notes: Text = ""
    completed: bool = False
    paused: bool = False
    reward_claimed: bool = False
