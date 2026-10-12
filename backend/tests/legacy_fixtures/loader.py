"""Read-only loader for legacy saves (format 1.0-1.2) as a test corpus (TI-12).

Test code on purpose: it is not part of the `app` package, so production code cannot
import it (backend/AGENTS.md §6). It never writes and only opens files for reading.

Every legacy field is either mapped or listed in a `DROPPED` set (reasons:
docs/data-model.md §4.2). A field in neither is a *gap* in the new model and fails the
corpus test. Documented repairs (docs/data-model.md §6) are counted in `repairs`.
"""

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.domain.ids import slugify
from app.domain.state import GameState

LEGACY_TESTS = Path(__file__).resolve().parents[3] / "legacy" / "tests"
FIXTURE_DIRS = [
    *sorted((LEGACY_TESTS / "followup_api_playtest" / "fixtures").glob("*/save")),
    LEGACY_TESTS / "e2e" / "fixtures" / "playthrough_save_start",
]

Raw = dict[str, Any]
_NONE = {None, "", "n/a", "none", "null"}
TIMESTAMPS = {"createdAt", "lastUpdated", "updatedAt", "createdAtTimestamp"}


def _k(names: str) -> set[str]:
    return set(names.split())


DROPPED = {
    "actor": TIMESTAMPS
    | _k(
        "maxHealth unspentAttributePoints unspentSkillPoints needBarApplicability "
        "healthRegenAppliedAt needBarRatesAppliedAt elapsedTime imagePrompt "
        "partyMembersAddedThisTurn partyMembersRemovedThisTurn "
        "partyMembershipChangedThisTurn consecutiveTravelActions lastActionWasTravel "
        "was_in_player_location_previous_round partyMemoryHistorySegments "
        "turnsSincePartyMemoryGeneration barterProfile barterStockUpdatedAt "
        "tradeRefusalExpiresAt thingListViewPreferences sexualTraits isInPlayerParty "
        "gearSlotsByType modState aiNotes characterArc goals personalityNotes "
        "personalityTraits personalityType"
    ),
    "thing": TIMESTAMPS | {"imagePrompt", "flags", "causeStatusEffect", "causeStatusEffects"},
    "location": TIMESTAMPS | _k("imagePrompt imageVariants npcIds isVehicle dangerLevel"),
    "exit": TIMESTAMPS | _k("destinationRegion relativeName exitObject imagePrompt type"),
    "region": TIMESTAMPS | {"locationIds", "vehicleInfo"},
    "region_stub": TIMESTAMPS | {"imageDataUrl", "originDirection", "originalName", "locationIds"},
    "faction": TIMESTAMPS | {"imagePrompt"},
    "stub": _k(
        "themeHint settingDescription regionName regionAverageLevel imageDataUrl "
        "targetRegionId targetRegionName targetRegionDescription targetRegionParentId "
        "targetRegionRelationship targetRegionRelativeLevel computedBaseLevel "
        "relativeLevelBase createOriginExit isVehicle vehicleType travelTimeMinutes "
        "originDirection originRegionId regionId stubDescription stubShortDescription "
        "locationHasWeather isRegionEntryStub"
    ),
    "setting": TIMESTAMPS | {"calendarDefinition", "modSettings", "unifiedTonalScale"},
    "history": _k(
        "metadata plausibility checkResults skillCheck slopRemoval summaryItems "
        "summaryTitle toolCalls travel lastEditedAt"
    ),
}


@dataclass
class LegacySave:
    path: Path
    state: GameState
    metadata: Raw
    exits_embedded: int
    repairs: Counter[str] = field(default_factory=Counter)


class LegacyFormatGap(Exception):
    """The legacy save contains data the new model cannot represent."""


def nid(value: str) -> str:
    """Legacy compact ids (`char_2`, `location_1772642705135_23cb59d7df9e`) -> `char-2`."""
    return value.strip().lower().replace("_", "-")


def opt_id(value: object) -> str | None:
    return nid(value) if isinstance(value, str) and value.strip().lower() not in _NONE else None


def text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def time(minutes: int | None) -> Raw | None:
    if minutes is None:
        return None
    day, minute = divmod(minutes, 1440)
    return {"day_index": day, "minute": minute}


def weather(value: object) -> str | None:
    """`LocationWeatherExposure.normalizeLocationWeatherExposure`."""
    lowered = str(value).strip().lower() if value is not None else ""
    if lowered in ("", "none", "null"):
        return None
    return {
        "true": "exposed",
        "yes": "exposed",
        "1": "exposed",
        "false": "none",
        "no": "none",
        "0": "none",
        "sheltered": "sheltered",
        "outside": "sheltered",
    }[lowered]


class _Loader:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.repairs: Counter[str] = Counter()
        self.gaps: list[str] = []

    def read(self, name: str, default: Any) -> Any:
        file = self.path / name
        if not file.exists():
            return default
        with file.open("rb") as f:  # read-only
            return json.load(f)

    def keys(self, kind: str, record: Raw, mapped: set[str]) -> None:
        unknown = record.keys() - mapped - DROPPED.get(kind, set())
        self.gaps += [f"{kind}.{key}" for key in sorted(unknown)]

    # --- shared pieces ---------------------------------------------------------------

    def effect(self, raw: Raw | None, owner: str) -> Raw | None:
        if not raw:
            return None
        self.keys(
            "status_effect",
            raw,
            _k(
                "id name description attributes skills needBars duration appliedAt applyToTarget "
                "applyToEquipper"
            ),
        )
        modifiers = raw.get("attributes") or raw.get("skills") or raw.get("needBars")
        name, description = text(raw.get("name")), text(raw.get("description"))
        if not modifiers and name.lower() in _NONE | {"n/a"}:
            self.repairs["placeholder status effect dropped"] += 1
            return None
        if raw.get("appliedAt") is not None:  # never set in the corpus
            self.gaps.append("status_effect.appliedAt (running effect)")
        duration = raw.get("duration")  # minutes; null or -1 = permanent
        remaining = None if duration is None or duration < 0 else duration
        return {
            "id": opt_id(raw.get("id")) or slugify(f"{owner}-{name or 'effect'}"),
            "name": name,
            "description": description or name or "-",
            "attributes": [
                {"target": slugify(m["attribute"]), "amount": m["modifier"]}
                for m in raw.get("attributes") or []
            ],
            "skills": [
                {"target": slugify(m["skill"]), "amount": m["modifier"]}
                for m in raw.get("skills") or []
            ],
            "need_bars": [
                {"bar": slugify(m["name"]), "delta": m["delta"]} for m in raw.get("needBars") or []
            ],
            "remaining_minutes": remaining,
        }

    def effects(self, raws: list[Raw], owner: str) -> list[Raw]:
        result: dict[str, Raw] = {}
        for raw in raws:
            converted = self.effect(raw, owner)
            if converted:
                result.setdefault(converted["id"], converted)
        return list(result.values())

    def number(self, value: object) -> float | None:
        try:
            return None if value is None else float(value)  # type: ignore[arg-type]
        except ValueError:  # "N/A"
            self.repairs["non-numeric item value/weight ignored"] += 1
            return None

    # --- entities --------------------------------------------------------------------

    def thing(self, t: Raw, slot_types: set[str]) -> Raw:
        self.keys(
            "thing",
            t,
            _k(
                "id name thingType description shortDescription metadata imageId itemTypeDetail "
                "rarity level relativeLevel slot attributeBonuses causeStatusEffectOnTarget "
                "causeStatusEffectOnEquipper statusEffects isCraftingStation isProcessingStation "
                "isSalvageable isVehicle isContainer requiresCheckToOpen containedThingIds "
                "containerContents isHarvestable lastHarvested previouslyHarvestedItems "
                "moduleSlots moduleType installedModuleIds implantSlot count"
            ),
        )
        md = t.get("metadata") or {}
        self.keys(
            "thing_metadata",
            md,
            _k(
                "attributeBonuses unscaledAttributeBonuses causeStatusEffectOnEquipper "
                "causeStatusEffectOnTarget causeStatusEffects containerContents containerId count "
                "isContainer isCraftingStation isHarvestable isProcessingStation isSalvageable "
                "itemType itemTypeDetail level lastHarvested locationId locationName ownerId "
                "playerId previouslyHarvestedItems properties rarity relativeLevel "
                "requiresCheckToOpen slot value weight"
            ),
        )
        target, equipper = [], []
        for e in [t.get("causeStatusEffect"), *(t.get("causeStatusEffects") or [])]:
            if e and e.get("applyToTarget"):
                target.append(e)
            if e and e.get("applyToEquipper"):
                equipper.append(e)
        target.append(t.get("causeStatusEffectOnTarget"))
        equipper.append(t.get("causeStatusEffectOnEquipper"))
        bonuses: Counter[str] = Counter()
        for b in t.get("attributeBonuses") or []:
            bonuses[slugify(b["attribute"])] += b["bonus"]
        gear_slot = opt_id(t.get("slot"))
        module_slots = [
            {"type": nid(s["type"]), **({"label": s["label"]} if s.get("label") else {})}
            for s in t.get("moduleSlots") or []
        ]
        if any(s["type"] not in slot_types for s in module_slots) or (
            module_slots and not gear_slot
        ):
            # legacy validated these on write and only warned on load (modules.md)
            self.repairs["invalid module slots dropped"] += 1
            module_slots = [s for s in module_slots if s["type"] in slot_types] if gear_slot else []
        value = self.number(md.get("value"))
        return {
            "id": nid(t["id"]),
            "name": t["name"],
            "kind": t.get("thingType") or "item",
            "description": text(t.get("description")),
            "short_description": text(t.get("shortDescription")),
            "properties": text(md.get("properties")),
            "image_id": opt_id(t.get("imageId")),
            "item_type": text(t.get("itemTypeDetail")) or None,
            "rarity": text(t.get("rarity")) or None,
            "level": t.get("level") or 1,
            "relative_level": t.get("relativeLevel") or 0,
            "value": None if value is None else round(value),
            "weight": self.number(md.get("weight")),
            "gear_slot": gear_slot,
            "attribute_bonuses": dict(bonuses),
            "effects_on_target": self.effects(target, t["id"]),
            "effects_on_equipper": self.effects(equipper, t["id"]),
            "status_effects": self.effects(t.get("statusEffects") or [], t["id"]),
            "is_crafting_station": bool(t.get("isCraftingStation")),
            "is_processing_station": bool(t.get("isProcessingStation")),
            "is_salvageable": bool(t.get("isSalvageable")),
            "is_vehicle": bool(t.get("isVehicle")),
            "is_container": bool(t.get("isContainer")),
            "requires_check_to_open": bool(t.get("requiresCheckToOpen")),
            "content_seeds": [
                {"name": c["name"], "count": c.get("count") or 1}
                for c in t.get("containerContents") or []
            ],
            "is_harvestable": bool(t.get("isHarvestable")),
            "last_harvested": time(t.get("lastHarvested")),
            "harvested_items": t.get("previouslyHarvestedItems") or [],
            "module_slots": module_slots,
            "module_type": opt_id(t.get("moduleType")),
            "installed_module_ids": [nid(i) for i in t.get("installedModuleIds") or []],
            "implant_slot": opt_id(t.get("implantSlot")),
        }

    def actor(self, p: Raw, things: dict[str, Raw], need_scale: int) -> Raw:
        self.keys(
            "actor",
            p,
            _k(
                "id name aliases description shortDescription class race gender imageId isNPC "
                "isHostile hiddenFromPlayer factionId level experience health healthAttribute "
                "attributes skills abilities declinedAbilities pendingAbilityOptionsByLevel "
                "partyMembers wasEverInPlayerParty statusEffects needBars inventory gear currency "
                "willingToTrade barterInventory currentLocation previousLocationId "
                "last_seen_location last_seen_time dispositions factionStandings relationships "
                "importantMemories personality resistances vulnerabilities isDead persistWhenDead "
                "corpseCountdown quests"
            ),
        )

        def held(ids: list[str]) -> Raw:
            return {nid(i): things[i].get("count") or 1 for i in ids}

        personality = p.get("personality") or {}
        arc = personality.get("characterArc") or {}
        seen = p.get("last_seen_location")
        return {
            "id": nid(p["id"]),
            "name": p["name"],
            "aliases": [a for a in p.get("aliases") or [] if text(a)],
            "description": text(p.get("description")),
            "short_description": text(p.get("shortDescription")),
            "class_name": text(p.get("class")),
            "race": text(p.get("race")),
            "gender": text(p.get("gender")),
            "image_id": opt_id(p.get("imageId")),
            "is_npc": bool(p.get("isNPC")),
            "is_hostile": bool(p.get("isHostile")),
            "hidden_from_player": bool(p.get("hiddenFromPlayer")),
            "faction_id": opt_id(p.get("factionId")),
            "level": p["level"],
            "experience": p.get("experience") or 0,
            "health": p["health"],
            "health_attribute": slugify(p.get("healthAttribute") or "constitution"),
            "attributes": {slugify(k): v for k, v in p["attributes"].items()},
            "skills": {slugify(k): v for k, v in p["skills"].items()},
            "abilities": [self.ability(a) for a in p.get("abilities") or []],
            "declined_abilities": [
                a if isinstance(a, str) else a["name"] for a in p.get("declinedAbilities") or []
            ],
            "pending_abilities": {
                int(level): [self.ability(a) for a in options]
                for level, options in (p.get("pendingAbilityOptionsByLevel") or {}).items()
            },
            "party_member_ids": [nid(i) for i in p.get("partyMembers") or []],
            "was_ever_in_party": bool(p.get("wasEverInPlayerParty")),
            "status_effects": self.effects(p.get("statusEffects") or [], p["id"]),
            "need_bars": {b["id"]: b["value"] * need_scale for b in p.get("needBars") or []},
            "inventory": held(p.get("inventory") or []),
            "gear": {
                slugify(label): nid(slot["itemId"])
                for label, slot in p["gear"].items()
                if slot.get("itemId")
            },
            "currency": p.get("currency") or 0,
            "willing_to_trade": p.get("willingToTrade", True),
            "trade_inventory": held(p.get("barterInventory") or []),
            "location_id": opt_id(p.get("currentLocation")),
            "previous_location_id": opt_id(p.get("previousLocationId")),
            "last_seen": {"location_id": nid(seen), "time": time(p["last_seen_time"])}
            if seen
            else None,
            "dispositions": {
                nid(a): {slugify(k): v for k, v in d.items()}
                for a, d in (p.get("dispositions") or {}).items()
            },
            "faction_standings": {nid(f): v for f, v in (p.get("factionStandings") or {}).items()},
            "relationships": {nid(a): r for a, r in (p.get("relationships") or {}).items()},
            "important_memories": p.get("importantMemories") or [],
            "personality": {
                "type": text(personality.get("type")),
                "traits": text(personality.get("traits")),
                "notes": text(personality.get("notes")),
                "goals": personality.get("goals") or [],
                "short_term_arc": text(arc.get("shortTerm")),
                "long_term_arc": text(arc.get("longTerm")),
                "ai_notes": text(personality.get("aiNotes")),
            },
            "resistances": text(p.get("resistances")),
            "vulnerabilities": text(p.get("vulnerabilities")),
            "is_dead": bool(p.get("isDead")),
            "persist_when_dead": bool(p.get("persistWhenDead")),
            "corpse_countdown": p.get("corpseCountdown"),
        }

    def ability(self, a: Raw) -> Raw:
        self.keys("ability", a, _k("name description shortDescription type level"))
        return {
            "name": a["name"],
            "description": text(a.get("description")),
            "short_description": text(a.get("shortDescription")),
            "type": text(a.get("type")),
            "level": a.get("level") or 1,
        }

    def quest(self, q: Raw) -> Raw:
        self.keys(
            "quest",
            q,
            _k(
                "id name description giverId giver giverName objectives rewardCurrency rewardXp "
                "rewardItems rewardFactionReputation rewardNpcDispositions secretNotes completed "
                "paused rewardClaimed"
            ),
        )
        return {
            "id": nid(q["id"]),
            "name": q["name"],
            "description": text(q.get("description")),
            "giver_id": opt_id(q.get("giverId")),
            "objectives": [
                {
                    "id": nid(o["id"]),
                    "description": o["description"],
                    "optional": bool(o.get("optional")),
                    "completed": bool(o.get("completed")),
                }
                for o in q.get("objectives") or []
            ],
            "rewards": {
                "currency": q.get("rewardCurrency") or 0,
                "xp": q.get("rewardXp") or 0,
                "items": q.get("rewardItems") or [],
                "faction_reputation": {
                    nid(f): v for f, v in (q.get("rewardFactionReputation") or {}).items()
                },
                "dispositions": [
                    {
                        "actor_id": nid(r["npcId"]),
                        "changes": [
                            {
                                "type": slugify(c["type"]),
                                "intensity": c["intensity"],
                                "reason": text(c.get("reason")),
                            }
                            for c in r.get("dispositions") or []
                        ],
                    }
                    for r in q.get("rewardNpcDispositions") or []
                ],
            },
            "secret_notes": text(q.get("secretNotes")),
            "completed": bool(q.get("completed")),
            "paused": bool(q.get("paused")),
            "reward_claimed": bool(q.get("rewardClaimed")),
        }

    def location(self, loc: Raw, locations: Raw) -> tuple[Raw, list[Raw]]:
        self.keys(
            "location",
            loc,
            _k(
                "id name description shortDescription regionId baseLevel controllingFactionId "
                "imageId isStub stubMetadata hasGeneratedStubs visited favorite lastVisitedTime "
                "generationHints characterConcepts enemyConcepts randomEvents statusEffects "
                "thingIds vehicleInfo exits"
            ),
        )
        hints = loc.get("generationHints") or {}
        stub = loc.get("stubMetadata")
        if stub and not loc.get("isStub"):  # never in the corpus
            self.gaps.append("location.stubMetadata (expanded location)")
        exits = []
        for exit_ in loc.get("exits", {}).values():
            self.keys(
                "exit",
                exit_,
                _k(
                    "id name description destination bidirectional travelTimeMinutes isVehicle "
                    "vehicleType imageId"
                ),
            )
            exits.append(
                {
                    "id": nid(exit_["id"]),
                    "from_location_id": nid(loc["id"]),
                    "to_location_id": nid(exit_["destination"]),
                    "name": exit_["name"],
                    "description": text(exit_.get("description")),
                    "travel_minutes": exit_.get("travelTimeMinutes") or 0,
                    "bidirectional": exit_.get("bidirectional") is not False,
                    "is_vehicle": bool(exit_.get("isVehicle")),
                    "vehicle_type": text(exit_.get("vehicleType")) or None,
                    "image_id": opt_id(exit_.get("imageId")),
                }
            )
        return {
            "id": nid(loc["id"]),
            "name": loc["name"],
            "description": text(loc.get("description")),
            "short_description": text(loc.get("shortDescription")),
            "region_id": nid(loc["regionId"]),
            "base_level": loc.get("baseLevel") or 1,
            "controlling_faction_id": opt_id(loc.get("controllingFactionId")),
            "image_id": opt_id(loc.get("imageId")),
            "is_stub": bool(loc.get("isStub")),
            "stub": self.stub(stub, locations) if stub else None,
            "has_generated_stubs": bool(loc.get("hasGeneratedStubs")),
            "visited": bool(loc.get("visited", not loc.get("isStub"))),
            "favorite": bool(loc.get("favorite")),
            "last_visited": time(loc.get("lastVisitedTime")),
            "generation_hints": {
                "weather": weather(hints.get("hasWeather")),
                "npcs": hints.get("numNpcs"),
                "hostiles": hints.get("numHostiles"),
                "items": hints.get("numItems"),
                "scenery": hints.get("numScenery"),
            },
            "character_concepts": loc.get("characterConcepts") or [],
            "enemy_concepts": loc.get("enemyConcepts") or [],
            "random_events": loc.get("randomEvents") or [],
            "status_effects": self.effects(loc.get("statusEffects") or [], loc["id"]),
            "things": {},  # filled from thingIds once the things are known
            "vehicle": self.vehicle(loc.get("vehicleInfo")),
        }, exits

    def stub(self, s: Raw, locations: Raw) -> Raw:
        self.keys(
            "stub",
            s,
            _k(
                "locationPurpose shortDescription blueprintDescription relativeLevel hasWeather "
                "numNpcs numHostiles originLocationId allowRename suggestedRegionExits"
            ),
        )
        region_stub = s.get("targetRegionId") if s.get("isRegionEntryStub") else None
        origin = s.get("originLocationId")
        if origin and origin not in locations:  # legacy left it dangling after an expansion
            self.repairs["dangling stub origin dropped"] += 1
            origin = None
        return {
            "purpose": text(s.get("locationPurpose")),
            "short_description": text(s.get("stubShortDescription") or s.get("shortDescription")),
            "blueprint_description": text(
                s.get("blueprintDescription") or s.get("stubDescription")
            ),
            "relative_level": s.get("relativeLevel"),
            "weather": weather(s.get("hasWeather", s.get("locationHasWeather"))),
            "npcs": s.get("numNpcs"),
            "hostiles": s.get("numHostiles"),
            "origin_location_id": opt_id(origin),
            "allow_rename": bool(s.get("allowRename")),
            "region_stub_id": opt_id(region_stub),
            "suggested_exits": [e for e in s.get("suggestedRegionExits") or [] if text(e)],
        }

    def vehicle(self, v: Raw | None) -> Raw | None:
        if not v:
            return None
        self.keys(
            "vehicle",
            v,
            _k(
                "terrainTypes icon destinations currentDestination pendingDestination ETA "
                "departureTime vehicleExitId"
            ),
        )
        pending = v.get("pendingDestination")
        return {
            "terrain_types": text(v.get("terrainTypes")),
            "icon": text(v.get("icon")),
            "destination_ids": [nid(d) for d in v.get("destinations") or []],
            "current_destination_id": opt_id(v.get("currentDestination")),
            "pending_destination": {
                "location_id": nid(pending["locationId"]),
                "region_id": opt_id(pending.get("regionId")),
            }
            if pending
            else None,
            "departure": time(v.get("departureTime")),
            "arrival": time(v.get("ETA")),
            "exit_id": opt_id(v.get("vehicleExitId")),
        }

    def region(self, r: Raw) -> Raw:
        self.keys(
            "region",
            r,
            _k(
                "id name description shortDescription parentRegionId entranceLocationId "
                "controllingFactionId averageLevel numImportantNPCs locationBlueprints "
                "characterConcepts enemyConcepts randomEvents secrets statusEffects weather "
                "weatherState isVehicle"
            ),
        )
        state = r.get("weatherState")
        return {
            "id": nid(r["id"]),
            "name": r["name"],
            "description": text(r.get("description")),
            "short_description": text(r.get("shortDescription")),
            "parent_region_id": opt_id(r.get("parentRegionId")),
            "entrance_location_id": opt_id(r.get("entranceLocationId")),
            "controlling_faction_id": opt_id(r.get("controllingFactionId")),
            "average_level": r.get("averageLevel") or 1,
            "important_npcs": r.get("numImportantNPCs") or 0,
            "location_blueprints": [self.blueprint(b) for b in r.get("locationBlueprints") or []],
            "character_concepts": r.get("characterConcepts") or [],
            "enemy_concepts": r.get("enemyConcepts") or [],
            "random_events": r.get("randomEvents") or [],
            "secrets": r.get("secrets") or [],
            "status_effects": self.effects(r.get("statusEffects") or [], r["id"]),
            "weather": {
                "dynamic": bool((r.get("weather") or {}).get("hasDynamicWeather", True)),
                "seasons": [
                    {
                        "season": s["seasonName"],
                        "weather_types": [
                            {
                                "name": w["name"],
                                "description": text(w.get("description")),
                                "relative_frequency": w.get("relativeFrequency") or 1,
                                "min_minutes": w["durationRange"]["minMinutes"],
                                "max_minutes": w["durationRange"]["maxMinutes"],
                            }
                            for w in s.get("weatherTypes") or []
                        ],
                    }
                    for s in (r.get("weather") or {}).get("seasonWeather") or []
                ],
            },
            "weather_state": {
                "season": state["seasonName"],
                "name": state["name"],
                "description": text(state.get("description")),
                "duration_minutes": state["durationMinutes"],
                "next_change_minutes": state["nextChangeMinutes"],
            }
            if state
            else None,
            "is_vehicle": bool(r.get("isVehicle")),
        }

    def blueprint(self, b: Raw) -> Raw:
        self.keys(
            "blueprint",
            b,
            _k(
                "name aliases shortDescription description controllingFaction exits hasWeather "
                "numNpcs numHostiles relativeLevel"
            ),
        )
        return {
            "name": b["name"],
            "aliases": [a for a in b.get("aliases") or [] if text(a)],
            "short_description": text(b.get("shortDescription")),
            "description": text(b.get("description")),
            "controlling_faction": text(b.get("controllingFaction")) or None,
            "exits": [
                {"target": e, "travel_minutes": 0}
                if isinstance(e, str)
                else {"target": e["target"], "travel_minutes": e.get("travelTimeMinutes") or 0}
                for e in b.get("exits") or []
            ],
            "weather": weather(b.get("hasWeather")),
            "npcs": b.get("numNpcs") or 0,
            "hostiles": b.get("numHostiles") or 0,
            "relative_level": b.get("relativeLevel") or 0,
        }

    def region_stub(self, s: Raw) -> Raw:
        self.keys(
            "region_stub",
            s,
            _k(
                "id name description relationship relativeLevel sourceRegionId parentRegionId "
                "entranceStubId exitLocationId controllingFactionId travelTimeMinutes "
                "createOriginExit"
            ),
        )
        return {
            "id": nid(s["id"]),
            "name": s["name"],
            "description": text(s.get("description")),
            "relation": s["relationship"].strip().lower(),
            "relative_level": s.get("relativeLevel") or 0,
            "source_region_id": nid(s["sourceRegionId"]),
            "parent_region_id": opt_id(s.get("parentRegionId")),
            "entrance_stub_id": nid(s["entranceStubId"]),
            "exit_location_id": nid(s["exitLocationId"]),
            "controlling_faction_id": opt_id(s.get("controllingFactionId")),
            "travel_minutes": s.get("travelTimeMinutes") or 0,
        }

    def faction(self, f: Raw) -> Raw:
        self.keys(
            "faction",
            f,
            _k(
                "id name description shortDescription homeRegionName violenceLevel tags goals "
                "assets relations reputationTiers imageId"
            ),
        )
        return {
            "id": nid(f["id"]),
            "name": f["name"],
            "description": text(f.get("description")),
            "short_description": text(f.get("shortDescription")),
            "home_region": text(f.get("homeRegionName")),
            "violence_level": f.get("violenceLevel", 1),
            "tags": f.get("tags") or [],
            "goals": f.get("goals") or [],
            "assets": [
                {
                    "name": a["name"],
                    "type": text(a.get("type")),
                    "description": text(a.get("description")),
                }
                for a in f.get("assets") or []
            ],
            "relations": {
                nid(k): {"status": v["status"], "notes": text(v.get("notes"))}
                for k, v in (f.get("relations") or {}).items()
            },
            "reputation_tiers": [
                {
                    "threshold": t["threshold"],
                    "label": t["label"],
                    "perks": t.get("perks") or [],
                    "penalties": t.get("penalties") or [],
                }
                for t in f.get("reputationTiers") or []
            ],
            "image_id": opt_id(f.get("imageId")),
        }

    def calendar(self, c: Raw) -> Raw:
        self.keys("calendar", c, _k("months weekdays yearName seasons holidays"))
        seasons = [s["name"] for s in c["seasons"]]
        months = [m["name"] for m in c["months"]]
        return {
            "year_name": text(c.get("yearName")),
            "months": [
                {
                    "name": m["name"],
                    "days": m["lengthDays"],
                    "season": seasons.index(m["seasonName"]),
                }
                for m in c["months"]
            ],
            "weekdays": c["weekdays"],
            "seasons": [
                {
                    "name": s["name"],
                    "description": text(s.get("description")),
                    "start_month": months.index(s["startMonth"]),
                    "start_day": s["startDay"],
                    "day_length_minutes": s.get("dayLengthMinutes") or 0,
                    "time_descriptions": [
                        {"minute": round(d["timeOfDay"] * 60), "description": d["description"]}
                        for d in s.get("timeDescriptions") or []
                    ],
                }
                for s in c["seasons"]
            ],
            "holidays": [
                {
                    "name": h["name"],
                    "description": text(h.get("description")),
                    "month": months.index(h["month"]),
                    "day": h["day"],
                }
                for h in c.get("holidays") or []
            ],
        }

    def world(self, s: Raw) -> Raw:
        self.keys(
            "setting",
            s,
            _k(
                "id name description theme genre tone difficulty magicLevel techLevel "
                "writingStyleNotes baseContextPreamble characterGenInstructions "
                "defaultStartingLocation startingLocationType currencyName currencyNamePlural "
                "currencyValueNotes availableClasses availableRaces defaultPlayerName "
                "defaultPlayerDescription defaultStartingCurrency playerStartingLevel "
                "defaultExistingSkills defaultFactions defaultFactionCount customSlopWords "
                "hidingAttribute hidingSkill perceptionAttribute perceptionSkill "
                "imagePromptPrefixCharacter imagePromptPrefixItem imagePromptPrefixLocation "
                "imagePromptPrefixScenery"
            ),
        )
        mods = s.get("modSettings") or {}
        modules, implants = mods.get("modules") or {}, mods.get("implants") or {}
        slot_types = [
            {
                "id": nid(t["id"]),
                "label": t.get("label") or t["id"],
                "description": text(t.get("description")),
            }
            for t in modules.get("slotTypes") or []
        ] or [{"id": "module", "label": "Module"}]
        tonal = s.get("unifiedTonalScale") or {}
        return {
            "id": nid(s["id"]),
            "name": s["name"],
            "language": "en",
            "description": text(s.get("description")),
            "theme": text(s.get("theme")),
            "genre": text(s.get("genre")),
            "tone": text(s.get("tone")),
            "difficulty": text(s.get("difficulty")),
            "magic_level": text(s.get("magicLevel")),
            "tech_level": text(s.get("techLevel")),
            "writing_style_notes": text(s.get("writingStyleNotes")),
            "context_preamble": text(s.get("baseContextPreamble")),
            "character_instructions": text(s.get("characterGenInstructions")),
            "starting_location_instructions": text(s.get("defaultStartingLocation")),
            "starting_location_type": text(s.get("startingLocationType")),
            "currency_name": text(s.get("currencyName")),
            "currency_name_plural": text(s.get("currencyNamePlural")),
            "currency_notes": text(s.get("currencyValueNotes")),
            "available_classes": s.get("availableClasses") or [],
            "available_races": s.get("availableRaces") or [],
            "default_player_name": text(s.get("defaultPlayerName")),
            "default_player_description": text(s.get("defaultPlayerDescription")),
            "starting_currency": s.get("defaultStartingCurrency") or 0,
            "starting_level": s.get("playerStartingLevel") or 1,
            "default_skills": s.get("defaultExistingSkills") or [],
            "default_factions": [self.faction(f) for f in s.get("defaultFactions") or []],
            "default_faction_count": s.get("defaultFactionCount") or 0,
            "custom_slop_words": s.get("customSlopWords") or [],
            "hiding_attribute": opt_id(s.get("hidingAttribute")),
            "hiding_skill": slugify(s["hidingSkill"]) if s.get("hidingSkill") else None,
            "perception_attribute": opt_id(s.get("perceptionAttribute")),
            "perception_skill": slugify(s["perceptionSkill"]) if s.get("perceptionSkill") else None,
            "tonal_scale": {
                axis: (tonal.get(axis) or {}).get("level")
                for axis in ("idealism", "grit", "focus", "seriousness")
            },
            "image_prefix_character": text(s.get("imagePromptPrefixCharacter")),
            "image_prefix_item": text(s.get("imagePromptPrefixItem")),
            "image_prefix_location": text(s.get("imagePromptPrefixLocation")),
            "image_prefix_scenery": text(s.get("imagePromptPrefixScenery")),
            "module_label": modules.get("itemLabel") or "Module",
            "module_slot_types": slot_types,
            "implant_label": implants.get("itemLabel") or "Implant",
        }

    def tracker(self, t: Raw) -> Raw:
        self.keys(
            "tracker",
            t,
            _k(
                "id name type value hiddenFromPlayer lastUpdatedWorldMinute description note "
                "countdownUntilWorldMinute createdAt updatedAt"
            ),
        )
        kind, value = t["type"], t.get("value")
        typed: Raw = {}
        if kind == "countdown":  # the stored text ("1 hour, 18 minutes") is derived
            typed = {"kind": "countdown", "until": time(t["countdownUntilWorldMinute"])}
        elif kind == "x_out_of_total":
            current, total = str(value).split("/")
            typed = {"kind": "progress", "value": float(current), "total": float(total)}
        elif kind in ("numerical_count", "percentage"):
            typed = {
                "kind": "count" if kind == "numerical_count" else "percentage",
                "value": float(str(value).rstrip("%")),
            }
        else:
            typed = {"kind": "text", "text": str(value)}
        return {
            "id": nid(t["id"]),
            "name": t["name"],
            "description": text(t.get("description")),
            "note": text(t.get("note")),
            "hidden_from_player": bool(t.get("hiddenFromPlayer")),
            "updated": time(t["lastUpdatedWorldMinute"]),
            **typed,
        }

    def scheduled_event(self, e: Raw) -> Raw:
        def game_time(value: Raw | None) -> Raw | None:
            return (
                {"day_index": value["dayIndex"], "minute": value["timeMinutes"]} if value else None
            )

        self.keys(
            "scheduled_event",
            e,
            _k(
                "id event regionId regionName locationId locationName targetWorldMinute "
                "targetWorldTime createdAtWorldMinute createdAtWorldTime status resolutionSummary "
                "playerProse resolvedAtWorldMinute resolvedAtWorldTime createdAt updatedAt"
            ),
        )
        return {
            "id": nid(e["id"]),
            "event": e["event"],
            "location_id": opt_id(e.get("locationId")),
            "region_id": opt_id(e.get("regionId")),
            "due": game_time(e["targetWorldTime"]),
            "created": game_time(e["createdAtWorldTime"]),
            "status": e.get("status") or "pending",
            "resolution_summary": text(e.get("resolutionSummary")),
            "player_prose": text(e.get("playerProse")),
            "resolved": game_time(e.get("resolvedAtWorldTime")),
        }

    def history(self, entry: Raw) -> Raw:
        self.keys(
            "history",
            entry,
            _k("id role type content summary parentId locationId timestamp"),
        )
        world_time = (entry.get("metadata") or {}).get("worldTime")
        return {
            "id": nid(entry["id"]),
            "role": entry["role"],
            "kind": entry.get("type"),
            "content": entry.get("content") or "",
            "summary": text(entry.get("summary")),
            "parent_id": opt_id(entry.get("parentId")),
            "location_id": opt_id(entry.get("locationId")),
            "time": {"day_index": world_time["dayIndex"], "minute": world_time["timeMinutes"]}
            if world_time
            else None,
            "created_at": entry.get("timestamp"),
        }

    # --- whole save ------------------------------------------------------------------

    def load(self) -> LegacySave:
        metadata = self.read("metadata.json", {})
        world = self.read("gameWorld.json", {})
        clock = self.read("worldTime.json", {})
        setting = self.world(self.read("setting.json", {}))
        slot_types = {t["id"] for t in setting["module_slot_types"]}
        raw_things = self.read("things.json", {})
        things = {nid(k): self.thing(t, slot_types) for k, t in raw_things.items()}
        players = self.read("allPlayers.json", {})
        # format 1.0 -> 1.1: need bars moved to a 10x scale (`Utils.#migrateLegacyNeedBarValues…`)
        need_scale = 10 if metadata.get("saveFileSaveVersion", 1) < 1.1 else 1
        actors = {nid(k): self.actor(p, raw_things, need_scale) for k, p in players.items()}
        player_id = nid(metadata["playerId"])
        quests = {
            nid(q["id"]): self.quest(q) for p in players.values() for q in p.get("quests") or []
        }
        for t in raw_things.values():  # containers hold their contents (D-07)
            things[nid(t["id"])]["contents"] = {
                nid(i): raw_things[i].get("count") or 1 for i in t.get("containedThingIds") or []
            }
        stubs = self.read("pendingRegionStubs.json", {})
        locations, exits = {}, {}
        for loc in world["locations"].values():
            converted, loc_exits = self.location(loc, world["locations"])
            converted["things"] = {
                nid(i): raw_things[i].get("count") or 1 for i in loc.get("thingIds") or []
            }
            locations[converted["id"]] = converted
            exits.update((e["id"], e) for e in loc_exits)
        global_only = set(map(nid, world.get("locationExits", {}))) - exits.keys()
        if global_only:
            self.gaps.append(f"{len(global_only)} exits without origin location")
        skills = {}
        for s in self.read("skills.json", []):
            skills[slugify(s["name"])] = {
                "id": slugify(s["name"]),
                "label": s["name"],
                "description": text(s.get("description")),
                "attribute": opt_id(s.get("attribute")),
            }
        for p in players.values():  # legacy registered such skills at runtime only (BUG-06)
            for label in p["skills"]:
                if slugify(label) not in skills:
                    skills[slugify(label)] = {"id": slugify(label), "label": label}
                    self.repairs["actor skill missing from skills.json registered"] += 1
        scenes = self.read("sceneSummaries.json", {}).get("scenes") or []
        state = {
            "schema_version": 1,
            "language": "en",
            "world": setting,
            "calendar": self.calendar(self.read("calendarDefinition.json", {})),
            "time": {"day_index": clock["dayIndex"], "minute": clock["timeMinutes"]},
            "rng": {"state": 0},
            "player_id": player_id,
            "actors": actors,
            "things": things,
            "locations": locations,
            "regions": {nid(k): self.region(r) for k, r in world["regions"].items()},
            "region_stubs": {nid(k): self.region_stub(s) for k, s in stubs.items()},
            "exits": exits,
            "factions": {
                nid(k): self.faction(f) for k, f in self.read("factions.json", {}).items()
            },
            "skills": skills,
            "quests": quests,
            "trackers": {
                nid(k): self.tracker(t) for k, t in self.read("trackers.json", {}).items()
            },
            "scheduled_events": {
                nid(k): self.scheduled_event(e)
                for k, e in self.read("scheduledEvents.json", {}).items()
            },
            "mystery_boxes": {
                nid(k): {
                    "id": nid(k),
                    "name": b["name"],
                    "keys": b.get("keys") or [],
                    "text": text(b.get("text")),
                    "resolved": bool(b.get("resolved")),
                    "mentions": b.get("mentions") or [],
                }
                for k, b in self.read("mysteryBoxes.json", {}).items()
            },
            "mystery_threads": {
                nid(k): {
                    "id": nid(k),
                    "name": t["name"],
                    "status": t.get("status") or "inactive",
                    "keys": t.get("keys") or [],
                    "summary": text(t.get("summary")),
                    "constraints": t.get("constraints") or [],
                    "box_ids": [nid(b) for b in t.get("boxIds") or []],
                }
                for k, t in self.read("mysteryThreads.json", {}).items()
            },
            "history": [self.history(e) for e in self.read("chatHistory.json", [])],
            "scenes": [
                {
                    "start_entry_id": nid(s["startEntryId"]),
                    "end_entry_id": nid(s["endEntryId"]),
                    "summary": s["summary"],
                    "details": s.get("details") or [],
                    "quotes": s.get("quotes") or [],
                }
                for s in scenes
            ],
        }
        if self.gaps:
            raise LegacyFormatGap(f"{self.path}: {sorted(set(self.gaps))}")
        # Through JSON and strict validation: the same path persistence uses (TI-15).
        game_state = GameState.model_validate_json(json.dumps(state), strict=True)
        return LegacySave(self.path, game_state, metadata, len(exits), self.repairs)


def load_legacy_save(path: Path) -> LegacySave:
    return _Loader(path).load()
