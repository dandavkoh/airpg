"""Lorebooks (FP-075). Source: `lorebook.js` (`LorebookManager`), SillyTavern world info JSON.

Entries are matched against the scene (action, place, region, characters present): constant
entries always, others when a key occurs as a whole word (legacy: any substring, so "cat"
matched "concatenate"). The highest priority comes first; entries are added while they fit
the token budget (about 4 characters per token, like legacy) and the first that does not fit
ends the list.
"""

import math
import re
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.domain.fields import Label, LongText, Name, Text
from app.domain.ids import Id

CHARS_PER_TOKEN = 4


def _keys(value: object) -> object:
    if isinstance(value, str):  # SillyTavern also stores comma separated keys
        return [k.strip() for k in value.split(",") if k.strip()]
    return value


class LoreEntry(BaseModel):
    uid: int = 0
    keys: Annotated[list[Label], BeforeValidator(_keys)] = Field(default=[], max_length=50)
    content: LongText = ""
    comment: Text = ""
    enabled: bool = True
    constant: bool = False
    priority: int = 10
    insertion_order: int = 100
    case_sensitive: bool = False


class Lorebook(BaseModel):
    id: Id
    name: Name
    enabled: bool = False
    entries: list[LoreEntry] = Field(default=[], max_length=2000)


class _SillyTavernEntry(BaseModel):
    """One entry of a SillyTavern export; unknown fields are ignored (import only)."""

    model_config = ConfigDict(extra="ignore")

    uid: int | None = None
    key: Annotated[list[str], BeforeValidator(_keys)] = []
    content: str = ""
    comment: str = ""
    enabled: bool | None = None
    disable: bool = False
    constant: bool = False
    priority: int = 10
    insertion_order: int = Field(100, alias="order")
    case_sensitive: bool = False


def from_sillytavern(book_id: str, name: str, raw: dict[str, Any]) -> Lorebook:
    """Imports `{"entries": {uid: entry} | [entry]}`; raises `ValueError` on another shape."""
    entries = raw.get("entries")
    if isinstance(entries, dict):
        items = list(entries.items())
    elif isinstance(entries, list):
        items = [(str(i), e) for i, e in enumerate(entries)]
    else:
        raise ValueError("a lorebook needs `entries`")
    converted = []
    for key, data in items:
        if not isinstance(data, dict):
            continue
        if "insertion_order" in data and "order" not in data:
            data = {**data, "order": data["insertion_order"]}
        e = _SillyTavernEntry.model_validate(data)
        converted.append(
            LoreEntry(
                uid=e.uid if e.uid is not None else (int(key) if key.isdigit() else 0),
                keys=[k for k in e.key if k][:50],
                content=e.content,
                comment=e.comment,
                enabled=(e.enabled if e.enabled is not None else True) and not e.disable,
                constant=e.constant,
                priority=e.priority,
                insertion_order=e.insertion_order,
                case_sensitive=e.case_sensitive,
            )
        )
    return Lorebook(id=book_id, name=name, entries=converted)


def tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def _hit(entry: LoreEntry, text: str) -> bool:
    flags = 0 if entry.case_sensitive else re.IGNORECASE
    return any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text, flags) for k in entry.keys)


def matching(books: list[Lorebook], text: str, budget: int) -> list[LoreEntry]:
    """Legacy `findMatchingEntries` + `trimToTokenBudget`, with whole-word keys."""
    active = [e for b in books if b.enabled for e in b.entries if e.enabled and e.content.strip()]
    found = [e for e in active if e.constant] + [
        e for e in active if not e.constant and _hit(e, text)
    ]
    found.sort(key=lambda e: (-e.priority, e.insertion_order))
    chosen, used = [], 0
    for entry in found:
        if used + tokens(entry.content) > budget:
            break
        chosen.append(entry)
        used += tokens(entry.content)
    return chosen
