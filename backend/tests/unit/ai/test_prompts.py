"""Prompt snapshots (architecture §7.5): rendering with a fixed fixture must match the files in
`snapshots/`. After an intended template change, regenerate and review the diff:

    uv run python -m tests.unit.ai.test_prompts
"""

from pathlib import Path

import pytest
from jinja2 import UndefinedError

from app.ai.context import game_state
from app.ai.prompts import render
from tests.factories import small_state

pytestmark = pytest.mark.feature("FP-115")
SNAPSHOTS = Path(__file__).parent / "snapshots"

SYSTEM = {
    "genre": "Low fantasy",
    "tone": "Grim, with dry humor",
    "language": "de",
    "banned_tropes": ["chosen one", "amnesia"],
    "extra_instructions": "Keep scenes short.",
}
BASE = {"preamble": "A solo campaign.", "game_state": "Location: The Rusty Anchor (tavern)."}
TASKS = {
    "intent": {
        "character_name": "Mara",
        "present": ["Old Tom", "Guard"],
        "action": "I pick the lock with my hairpin.",
        "currency": "12 silver",
        "skills": ["Lockpicking", "Stealth", "Persuasion"],
    },
    "narration": {
        "character_name": "Mara",
        "action": "I pick the lock with my hairpin.",
        "outcome": "barely_succeeded",
        "writing_style_notes": "Short sentences.",
        "mystery_capacity_full": True,
    },
    "extract_changes": {"narration": "Mara slips the hairpin into her sleeve and steps inside."},
    "intro": {},
    "generate_region": {
        "region_name": "Store Interior",
        "region_description": "A cramped general store.",
        "entered_from": "Square",
    },
}
_STATE = small_state()
_EXITS = [(e, _STATE.locations[e.to_location_id]) for e in _STATE.exits.values()][:2]
TASKS |= {
    "expand_location": {
        "location": _STATE.locations["store-door"],
        "origin": _STATE.locations["square"],
        "existing_exits": _EXITS,
        "attributes": ["strength", "wisdom"],
        "gear_slots": ["hands", "head"],
    },
    "new_game": {
        "player": _STATE.actors["hero"],
        "world": _STATE.world,
        "gear_slots": ["hands", "head"],
        "region_name": "the starting region",
        "region_description": "A village by the sea.",
        "entered_from": None,
    },
}


def rendered() -> dict[str, str]:
    out = {"system": render("system.j2", **SYSTEM), "game_state": game_state(small_state())}
    for task, context in TASKS.items():
        out[task] = render("base_context.j2", task=f"tasks/{task}.j2", **BASE, **context)
    return out


@pytest.mark.parametrize("name", ["system", "game_state", *TASKS])
def test_prompt_matches_snapshot(name: str) -> None:
    assert rendered()[name] == (SNAPSHOTS / f"{name}.txt").read_text()


def test_missing_variables_fail_instead_of_rendering_empty() -> None:
    with pytest.raises(UndefinedError):
        render("tasks/intent.j2", character_name="Mara")


def test_optional_blocks_disappear_without_their_values() -> None:
    minimal = render("system.j2", genre="g", tone="t", language="en", banned_tropes=[])
    assert "Banned tropes" not in minimal and "None" not in minimal


if __name__ == "__main__":
    SNAPSHOTS.mkdir(exist_ok=True)
    for name, text in rendered().items():
        (SNAPSHOTS / f"{name}.txt").write_text(text)
