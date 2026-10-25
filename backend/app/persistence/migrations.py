"""Linear schema migrations for `state.json` (FP-102, architecture §8.3).

`MIGRATIONS[n]` turns a raw version-n document into version n+1. Every step gets a test
with a version-n fixture. The repository snapshots the file before migrating and writes
the result back atomically.
"""

import copy
from collections.abc import Callable, Mapping
from typing import Any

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


MIGRATIONS: dict[int, Migration] = {1: _drop_faction_count, 2: _add_initiative}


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
