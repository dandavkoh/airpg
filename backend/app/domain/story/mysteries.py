"""Mystery boxes and threads (FP-093). Source: `MysteryBox.js`, `MysteryThread.js`
(`toJSON`). The 28 legacy saves contain none; the model follows the legacy serializers."""

from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel

from app.domain.errors import RuleViolation
from app.domain.fields import Label, Name, Text
from app.domain.ids import Id, new_id
from app.domain.naming import normalize

if TYPE_CHECKING:
    from app.domain.state import GameState


class Mention(BaseModel):
    name: Name
    context: Text = ""


class MysteryBox(BaseModel):
    id: Id
    name: Name
    keys: list[Label] = []
    text: Text = ""
    resolved: bool = False
    mentions: list[Mention] = []


class ThreadStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CONCLUDED = "concluded"


class MysteryThread(BaseModel):
    id: Id
    name: Name
    status: ThreadStatus = ThreadStatus.INACTIVE
    keys: list[Label] = []
    summary: Text = ""
    constraints: list[Text] = []
    box_ids: list[Id] = []


# --- notes and limits (legacy `mystery_threads.max_active`, `max_unresolved_boxes_per_thread`)


def _open(state: "GameState", thread: MysteryThread) -> int:
    return sum(not state.mystery_boxes[b].resolved for b in thread.box_ids)


def active_threads(state: "GameState") -> list[MysteryThread]:
    return [t for t in state.mystery_threads.values() if t.status is ThreadStatus.ACTIVE]


def capacity_full(state: "GameState", max_threads: int, per_thread: int) -> bool:
    """No room for a new mystery: every allowed thread exists and is full (legacy
    `mysteryCapacity.full`, which tells the narrator not to start new ones)."""
    active = active_threads(state)
    return len(active) >= max_threads and all(_open(state, t) >= per_thread for t in active)


def note(
    state: "GameState",
    *,
    box_id: str | None,
    name: str,
    text: str,
    thread: str | None,
    resolved: bool,
    max_threads: int,
    per_thread: int,
) -> None:
    """Updates a box, or opens one in the named (or a new) thread within the limits.
    A thread whose boxes are all resolved is concluded."""
    if box_id is not None:
        box = state.mystery_boxes.get(box_id)
        if box is None:
            raise RuleViolation("unknown_reference", f"unknown mystery box {box_id!r}")
        box.text, box.resolved = text or box.text, resolved
    else:
        home = next(
            (t for t in active_threads(state) if thread and normalize(t.name) == normalize(thread)),
            None,
        )
        if home is None:
            if len(active_threads(state)) >= max_threads:
                raise RuleViolation("mystery_capacity", f"at most {max_threads} active threads")
            home = MysteryThread(
                id=new_id(thread or name, state.mystery_threads, "thread"),
                name=thread or name,
                status=ThreadStatus.ACTIVE,
            )
            state.mystery_threads[home.id] = home
        if not resolved and _open(state, home) >= per_thread:
            raise RuleViolation("mystery_capacity", f"at most {per_thread} open boxes per thread")
        box = MysteryBox(
            id=new_id(name, state.mystery_boxes, "mystery"), name=name, text=text, resolved=resolved
        )
        state.mystery_boxes[box.id] = box
        home.box_ids.append(box.id)
    for t in state.mystery_threads.values():
        if t.status is ThreadStatus.ACTIVE and t.box_ids and _open(state, t) == 0:
            t.status = ThreadStatus.CONCLUDED
