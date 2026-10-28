"""Scripted AI answers for FakeGateway: a small frontier-fantasy world (tests and demo).

Purposes: `generation` (structured world content), `intent`, `narration`, `extraction`.
"""

import json
from typing import Any


def dumps(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False)


def location(
    name: str, *exits: tuple[str, int], weather: str = "exposed", **kw: Any
) -> dict[str, Any]:
    return {
        "name": name,
        "short_description": f"{name}, a quiet place.",
        "weather": weather,
        "exits": [{"to": to, "travel_minutes": m} for to, m in exits],
    } | kw


START_REGION = {  # new game, part 2 (StartRegionPlan); part 1 only with new factions
    "name": "Millbrook Hamlet",
    "description": "A farming hamlet where the river road meets the mill race.",
    "short_description": "Farming hamlet on the river road.",
    "weather": {
        "dynamic": True,
        "seasons": [
            {
                "season": season,
                "weather_types": [
                    {
                        "name": "Clear",
                        "description": "Open sky over the fields.",
                        "relative_frequency": 3,
                        "min_minutes": 120,
                        "max_minutes": 480,
                    },
                    {
                        "name": "Rain",
                        "description": "Steady rain on thatched roofs.",
                        "relative_frequency": 1,
                        "min_minutes": 60,
                        "max_minutes": 240,
                    },
                ],
            }
            for season in ("Winter", "Spring", "Summer", "Autumn")
        ],
    },
    "locations": [
        location("Village Green", ("Old Mill", 5), ("River Dock", 4), npcs=2),
        location("Old Mill", weather="sheltered"),
        location("River Dock", ("Old Mill", 6)),
    ],
    "region_exits": [
        {
            "name": "Thornwood",
            "description": "Dark woods east of the river.",
            "relation": "adjacent",
            "from_location": "River Dock",
            "travel_minutes": 30,
        }
    ],
}

START_KIT = {  # new game, part 3 (StartKit)
    "player_abilities": [
        {"name": n, "description": f"{n}, learned on the road.", "type": t}
        for n, t in (
            ("Trail Sense", "Passive"),
            ("Quick Draw", "Active"),
            ("Second Wind", "Triggered"),
        )
    ],
    "player_items": [
        {
            "name": "Walking Staff",
            "description": "Ash wood, worn smooth.",
            "item_type": "weapon",
            "gear_slot": "hands",
            "value": 2,
            "weight": 1.5,
        },
        {"name": "Bread Loaf", "description": "Yesterday's bread.", "item_type": "consumable"},
    ],
}


def details(
    *npcs: str, things: tuple[str, ...] = ("Rain Barrel",), exits: tuple[str, ...] = ()
) -> dict[str, Any]:
    return {
        "description": "Packed earth, a few benches and the smell of bread.",
        "short_description": "Open ground between cottages.",
        "danger_level": 1,
        "weather": "exposed",
        "npcs": [
            {
                "name": n,
                "description": f"{n} has lived here all their life.",
                "class_name": "Farmer",
                "race": "Human",
                "faction": "Valley Wardens",
                "attributes": {"strength": "above_average", "wisdom": "excellent"},
                "memories": [f"{n} grew up by the river.", "The last winter was hard."],
            }
            for n in npcs
        ],
        "things": [{"name": t, "description": f"A {t.lower()}.", "kind": "scenery"} for t in things]
        + [{"name": "Apple", "description": "A red apple.", "item_type": "consumable", "value": 1}],
        "new_exits": [
            {"kind": "location", "name": e, "description": f"A path to {e}.", "travel_minutes": 3}
            for e in exits
        ],
    }


REGION = {
    "description": "Old oaks and thorny undergrowth.",
    "locations": [
        location("Forest Edge", ("Hunter's Camp", 10)),
        location("Hunter's Camp", weather="sheltered"),
    ],
}


def new_game_script() -> list[str]:
    """`generation` answers for a new game: start region, starting kit, start location."""
    return [dumps(START_REGION), dumps(START_KIT), dumps(details("Hedda Brook", "Old Tam"))]


NEW_GAME_REQUEST = {
    "name": "Valley Days",
    "world_profile_id": "frontier-fantasy",
    "character": {"name": "Ash", "class_name": "Ranger", "attributes": {"dexterity": 13}},
    "seed": 11,
}
INTRO = "Morning mist lies on the Village Green. Hedda Brook waves you over."


def new_game_answers() -> dict[str, list[str]]:
    """FakeGateway script for `POST /campaigns`: start region, start location, intro."""
    return {"generation": new_game_script(), "narration": [INTRO]}


def intent(
    kind: str = "trivial",
    minutes: int = 5,
    check: dict[str, Any] | None = None,
    reason: str = "Fine.",
) -> str:
    return dumps({"reason": reason, "type": kind, "check": check, "minutes": minutes})


def check(
    skill: str = "Perception", attribute: str = "wisdom", difficulty: str = "easy", **kw: Any
) -> dict[str, Any]:
    return {
        "reason": "It is not obvious.",
        "skill": skill,
        "attribute": attribute,
        "difficulty": difficulty,
    } | kw


def changes(*items: dict[str, Any]) -> str:
    return dumps({"changes": list(items)})


def turn(narration: str, intent_json: str, changes_json: str = changes()) -> dict[str, list[Any]]:
    """Answers for one normal turn (three calls)."""
    return {"intent": [intent_json], "narration": [narration], "extraction": [changes_json]}


def memories(*npcs: dict[str, Any]) -> dict[str, list[str]]:
    """Answer of the NPC memory pass when the player leaves a place with witnesses."""
    return {"npc_memories": [dumps({"npcs": list(npcs)})]}
