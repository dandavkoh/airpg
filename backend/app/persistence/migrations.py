"""Linear schema migrations for `state.json` (FP-102, architecture §8.3).

`MIGRATIONS[n]` turns a raw version-n document into version n+1. Every step gets a test
with a version-n fixture. The repository snapshots the file before migrating and writes
the result back atomically.
"""

import copy
from collections.abc import Callable, Mapping
from typing import Any

from app.domain.characters.actor import MAX_GOALS
from app.domain.state import SCHEMA_VERSION

Raw = dict[str, Any]
Migration = Callable[[Raw], Raw]


def _drop_faction_count(doc: Raw) -> Raw:
    """1 -> 2: the campaign rule `faction_count` was never read; the world profile's
    `default_faction_count` sets how many factions a new game has."""
    rules = doc.get("rules")
    if isinstance(rules, dict):
        doc["rules"] = {k: v for k, v in rules.items() if k != "faction_count"}
    return doc


def _add_initiative(doc: Raw) -> Raw:
    """2 -> 3: a fight keeps its initiative order (`combat`); a fight under way rolls it on
    its next turn."""
    doc.setdefault("combat", None)
    return doc


def _memories_replace_relationships(doc: Raw) -> Raw:
    """3 -> 4: NPC relationships become the newest memories ("Tom: trusts him"); every actor
    keeps as many memories and goals as the prompt shows (the snapshot keeps the rest)."""
    rules = doc.get("rules") if isinstance(doc.get("rules"), dict) else None
    keep = 10
    if rules is not None:
        keep = max(1, min(rules.get("max_memories", 30), rules.get("max_memories_to_recall", 10)))
        doc["rules"] = {k: v for k, v in rules.items() if k != "max_memories_to_recall"}
        doc["rules"]["max_memories"] = keep
    actors = doc.get("actors") or {}
    for actor in actors.values():
        about = actor.pop("relationships", None) or {}
        names = [f"{actors[i].get('name', i) if i in actors else i}: {t}" for i, t in about.items()]
        actor["important_memories"] = [*actor.get("important_memories", []), *names][-keep:]
        personality = actor.get("personality")
        if isinstance(personality, dict) and "goals" in personality:
            personality["goals"] = personality["goals"][:MAX_GOALS]
    return doc


MIGRATIONS: dict[int, Migration] = {
    1: _drop_faction_count,
    2: _add_initiative,
    3: _memories_replace_relationships,
}


class MigrationError(ValueError):
    pass


def migrate(
    raw: Raw, migrations: Mapping[int, Migration] = MIGRATIONS, target: int = SCHEMA_VERSION
) -> Raw:
    """Returns the document at `target`; the input is not modified."""
    version = raw.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise MigrationError(f"invalid schema_version {version!r}")
    if version > target:
        raise MigrationError(f"schema_version {version} is newer than this app ({target})")
    doc = copy.deepcopy(raw)
    while version < target:
        if version not in migrations:
            raise MigrationError(f"no migration from schema_version {version}")
        doc = migrations[version](doc)
        version += 1
        doc["schema_version"] = version
    return doc
