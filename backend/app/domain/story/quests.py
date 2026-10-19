"""Quests (FP-090, BUG-13). Source: `Quest.js` (`toJSON`, `QuestObjective.toJSON`),
`QuestConfirmationManager.js`, `quest_disposition_reward_delta.js`.

Legacy nested quests inside the player record and indexed them by name (BUG-13); here
they live in `GameState.quests`, keyed by a unique id.
"""

import math

from pydantic import BaseModel, Field

from app.domain.fields import Name, Text
from app.domain.ids import Id


class Objective(BaseModel):
    id: Id
    description: Text = Field(min_length=1)
    optional: bool = False
    completed: bool = False


class QuestDispositionChange(BaseModel):
    type: Id  # a disposition type from defs/dispositions.yaml
    intensity: int
    reason: Text = ""


class QuestDispositionReward(BaseModel):
    actor_id: Id
    changes: list[QuestDispositionChange] = []


class QuestRewards(BaseModel):
    currency: int = Field(0, ge=0)
    xp: int = Field(0, ge=0)
    items: list[Text] = []  # item descriptions; generated when the reward is claimed
    faction_reputation: dict[Id, int] = {}
    dispositions: list[QuestDispositionReward] = []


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


def disposition_reward_delta(intensity: int, typical_step: int, big_step: int) -> int:
    """Legacy `resolveQuestDispositionRewardDelta`: -10 is the big step down; -3..3 are that
    many typical steps; beyond that half as many; never rounded to zero."""
    if intensity == 0:
        return 0
    if intensity == -10:
        return -big_step
    scaled = intensity * typical_step if -3 <= intensity <= 3 else intensity / 2 * typical_step
    rounded = int(math.floor(scaled + 0.5)) if scaled > 0 else -int(math.floor(-scaled + 0.5))
    return rounded or (1 if intensity > 0 else -1)


def completes(quest: Quest, objective_id: str) -> bool:
    """Would completing `objective_id` complete the quest (all required objectives done)?"""
    return all(o.completed or o.id == objective_id for o in quest.objectives if not o.optional)
