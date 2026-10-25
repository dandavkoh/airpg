"""Prompt snapshots (architecture §7.5): rendering with a fixed fixture must match the files in
`snapshots/`. After an intended template change, regenerate and review the diff:

    uv run python -m tests.unit.ai.test_prompts
"""

from pathlib import Path

import pytest
from jinja2 import UndefinedError

from app.ai.context import disposition_types, game_state, need_triggers
from app.ai.prompts import render
from app.ai.schemas.combat import NpcAction
from app.application.spellcasting import SpellCast
from app.domain.characters.actor import Ability
from app.domain.combat import AttackOutcome
from app.domain.rules.combat import AttackResult
from app.domain.world.region import SeasonWeather, Weather, WeatherState, WeatherType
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
    "extract_changes": {
        "narration": "Mara slips the hairpin into her sleeve and steps inside.",
        "disposition_types": disposition_types()[:1],
        "need_triggers": need_triggers(small_state().actors["hero"])[:1],
    },
    "intro": {},
    "generate_region": {
        "region_name": "Store Interior",
        "region_description": "A cramped general store.",
        "entered_from": "Square",
        "seasons": ["Winter", "Spring"],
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
        "important_left": 1,
        "abilities_per_level": 3,
    },
    "new_factions": {"new_factions": 2, "factions": list(_STATE.factions.values())},
    "start_region": {
        "player": _STATE.actors["hero"],
        "world": _STATE.world,
        "region_name": "the starting region",
        "region_description": "A village by the sea.",
        "entered_from": None,
        "seasons": ["Winter", "Spring"],
    },
    "start_kit": {
        "player": _STATE.actors["hero"],
        "region": _STATE.regions["village"],
        "gear_slots": ["hands", "head"],
        "factions": list(_STATE.factions.values()),
        "reputation_range": (-80, 20),
        "abilities_per_level": 3,
        "magic": "rare, feared",
        "max_spells": 3,
    },
    "generate_calendar": {"world": _STATE.world},
    "scheduled_event": {"event": _STATE.scheduled_events["bell"], "player_present": False},
    "random_event": {"seed": "Two NPCs banter.", "writing_style_notes": "Short sentences."},
    "craft_check": {
        "mode": "craft",
        "station": None,
        "target": None,
        "inputs": [_STATE.things["tea"]],
        "intended_name": "Tea Brick",
        "intended_kind": "item",
        "notes": "Pressed hard.",
        "skills": ["Crafting"],
    },
    "craft_result": {
        "mode": "salvage",
        "station": None,
        "target": _STATE.things["sword"],
        "inputs": [],
        "intended_name": None,
        "intended_kind": "item",
        "degree": "barely_failed",
    },
    "container_contents": {"container": _STATE.things["chest"], "gear_slots": ["hands"]},
    "open_container": {
        "container": _STATE.things["chest"],
        "action": "I pry the lid.",
        "character_name": "Hero",
        "skills": ["Lockpicking"],
    },
    "barter_prices": {
        "npc": _STATE.actors["mira"],
        "player": _STATE.actors["hero"],
        "refreshing": True,
        "max_new_stock": 16,
        "haggle": {
            "offer": "Five coins?",
            "check": {"player_total": 14, "merchant_total": 9, "margin": 5, "outcome": "success"},
            "history": [],
        },
        "player_items": [(_STATE.things["tea"], 3, 0)],
        "merchant_items": [],
    },
    "question": {"question": "Who owns the mill?"},
    "generic_prompt": {"instruction": "Make the green muddy."},
    "hostile_arrival": {
        "location": _STATE.locations["square"],
        "count": 2,
        "faction": None,
        "abilities_per_level": 3,
    },
    "plot_analysis": {"entries": _STATE.history, "axes": {"grit": "Grit: How the world looks"}},
    "mystery_cleanup": {"boxes": list(_STATE.mystery_boxes.values()), "entries": _STATE.history},
    "image_prompt": {
        "kind": "location",
        "subject": "Kitchen",
        "description": "Pots and a hearth.",
        "season": "Use warm artificial light and heavier textiles.",
    },
    "npc_details": {"npcs": [_STATE.actors["mira"]], "abilities_per_level": 3},
    "npc_progression": {
        "npc": _STATE.actors["mira"],
        "skills": list(_STATE.skills.values()),
        "ability_count": 3,
        "required": 3,
        "attribute_points": 3,
        "skill_points": 2,
    },
    "slop_remover": {
        "prose": "The harmonic resonance hummed.",
        "words": ["harmonic", "resonance"],
        "ngrams": ["took deep breath"],
        "regexes": ["Ban use of 'a beat' in prose."],
        "tropes": ["Adds nothing. Always omit."],
    },
    "scene_summary": {"entries": _STATE.history},
    "short_descriptions": {"entities": [("location", _STATE.locations["kitchen"])]},
    "offscreen": {
        "candidates": [_STATE.actors["mira"]],
        "places": list(_STATE.locations.values()),
        "count": 1,
    },
    "ability_options": {
        "player": _STATE.actors["hero"],
        "level": 2,
        "count": 6,
        "required": 3,
        "excluded": ["Stove Mastery"],
    },
    "action_suggestions": {},
    "quest_check": {"quests": list(_STATE.quests.values()), "entries": _STATE.history},
    "housekeeping": {
        "entries": _STATE.history,
        "max_trackers": 15,
    },
    "npc_memories": {
        "npcs": [_STATE.actors["mira"]],
        "entries": _STATE.history,
        "disposition_types": disposition_types()[:1],
        "need_triggers": need_triggers(small_state().actors["hero"])[:1],
    },
    "npc_turns": {
        "actors": [_STATE.actors["mira"]],
        "hostile": [],
        "in_combat": True,
        "max_friendly": 2,
        "max_hostile": 2,
    },
    "npc_narration": {
        "actions": [NpcAction(actor_id="mira", action="Mira ducks behind the stall.")],
        "attacks": [
            AttackOutcome(
                attacker_id="mira",
                target_id="hero",
                weapon_id=None,
                result=AttackResult(
                    die=14,
                    hit_total=18,
                    hit_dc=12,
                    defense=0,
                    hit=True,
                    hit_degree=1.2,
                    damage=7,
                    remaining_health=13,
                    defeated=False,
                ),
            )
        ],
        "spells": {
            "mira": SpellCast(
                spell_id="warm-broth",
                name="Warm Broth",
                effect_summary="Heals a little.",
                cost=10,
                cast=True,
            )
        },
        "mana_bar": "mana",
        "actors": _STATE.actors,
        "writing_style_notes": "",
    },
}


def rendered() -> dict[str, str]:
    weathered = small_state()
    snow = WeatherType(name="Snow", min_minutes=60, max_minutes=60)
    weathered.regions["village"].weather = Weather(
        seasons=[SeasonWeather(season="Winter", weather_types=[snow])]
    )
    weathered.regions["village"].weather_state = WeatherState(
        season="Winter",
        name="Snow",
        description="Fine snow.",
        duration_minutes=60,
        next_change_minutes=4000,
    )
    out = {"system": render("system.j2", **SYSTEM), "game_state": game_state(weathered)}
    out["generate_calendar"] = render("tasks/generate_calendar.j2", world=_STATE.world)
    for task, context in TASKS.items():
        if task == "generate_calendar":
            continue
        out[task] = render("base_context.j2", task=f"tasks/{task}.j2", **BASE, **context)
    return out


@pytest.mark.parametrize("name", ["system", "game_state", *TASKS])
def test_prompt_matches_snapshot(name: str) -> None:
    assert rendered()[name] == (SNAPSHOTS / f"{name}.txt").read_text(encoding="utf-8")


def test_missing_variables_fail_instead_of_rendering_empty() -> None:
    with pytest.raises(UndefinedError):
        render("tasks/intent.j2", character_name="Mara")


@pytest.mark.feature("NF-14")
def test_present_characters_show_their_goals_so_they_act_on_them() -> None:
    state = small_state()
    assert "    Goals: Feed the village" in game_state(state)
    state.actors["mira"].is_dead = True  # the dead pursue nothing
    assert "Goals:" not in game_state(state)


@pytest.mark.feature("FP-034")
def test_the_ai_sees_the_players_abilities_working_at_the_players_level() -> None:
    """Abilities have no level of their own: every turn says they work at the player's level."""
    state = small_state()
    hero = state.actors[state.player_id]
    assert "<abilities" not in game_state(state)
    hero.level = 4
    hero.abilities = [
        Ability(name="Lantern Eyes", short_description="Sees in the dark.", type="Passive")
    ]
    shown = game_state(state)
    assert "    - Lantern Eyes (Passive): Sees in the dark." in shown
    assert "strength of a level 4 character" in shown


def test_optional_blocks_disappear_without_their_values() -> None:
    minimal = render("system.j2", genre="g", tone="t", language="en", banned_tropes=[])
    assert "Banned tropes" not in minimal and "None" not in minimal


if __name__ == "__main__":
    SNAPSHOTS.mkdir(exist_ok=True)
    for name, text in rendered().items():
        (SNAPSHOTS / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
