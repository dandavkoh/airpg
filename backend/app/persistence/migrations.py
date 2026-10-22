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


def _abilities_without_level(raw: Raw) -> Raw:
    """1 -> 2: abilities have no level of their own; they grow with their owner (FP-034)."""
    for actor in (raw.get("actors") or {}).values():
        if "abilities" in actor:
            actor["abilities"] = [_unlevelled(a) for a in actor["abilities"]]
        if "pending_abilities" in actor:
            actor["pending_abilities"] = {
                k: [_unlevelled(a) for a in v] for k, v in actor["pending_abilities"].items()
            }
    return raw


def _unlevelled(ability: Raw) -> Raw:
    return {k: v for k, v in ability.items() if k != "level"}


MIGRATIONS: dict[int, Migration] = {1: _abilities_without_level}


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
