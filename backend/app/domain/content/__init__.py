"""Shipped start content (NF-13): world profiles with calendar and start time.

Static program files, read like `app/domain/defs`; user profiles are stored separately.
"""

import json
from functools import cache
from importlib.resources import files

from app.domain.world.calendar import Calendar
from app.domain.world.profile import StartProfile


def _read(name: str) -> dict[str, object]:
    raw = json.loads(files(__package__).joinpath(f"{name}.json").read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    raw.pop("_source", None)
    return raw


@cache
def start_profiles() -> dict[str, StartProfile]:
    profiles = {}
    for entry in sorted(files(__package__).iterdir(), key=lambda f: f.name):
        if entry.name.endswith(".json") and not entry.name.startswith("calendar_"):
            raw = _read(entry.name.removesuffix(".json"))
            raw["calendar"] = _read(str(raw["calendar"]))
            profile = StartProfile.model_validate(raw)
            profiles[profile.profile.id] = profile
    return profiles


def default_calendar() -> Calendar:
    """The Gregorian calendar (legacy `Globals.generateCalendarDefinition`)."""
    return Calendar.model_validate(_read("calendar_gregorian"))
