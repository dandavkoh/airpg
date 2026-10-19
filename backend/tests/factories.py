"""A small but complete `GameState` that touches every collection and cross-reference."""

from datetime import UTC, datetime

from app.domain.characters.actor import Ability, Actor, Personality
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spells import ManaUsage, Spell
from app.domain.characters.status_effects import EffectModifier, StatusEffect
from app.domain.items.thing import ContainerSeed, ModuleSlot, Thing, ThingKind
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.story.factions import Faction, FactionRelation, ReputationTier
from app.domain.story.history import HistoryEntry, Quote, Role, SceneSummary
from app.domain.story.mysteries import MysteryBox, MysteryThread
from app.domain.story.quests import (
    Objective,
    Quest,
    QuestDispositionChange,
    QuestDispositionReward,
    QuestRewards,
)
from app.domain.story.trackers import Tracker, TrackerKind
from app.domain.world.calendar import Calendar, Holiday, Month, Season
from app.domain.world.exits import Exit
from app.domain.world.location import Location, StubInfo
from app.domain.world.profile import ModuleSlotType, WorldProfile
from app.domain.world.region import Region, RegionRelation, RegionStub
from app.domain.world.scheduled_events import ScheduledEvent
from app.domain.world.time import GameTime

ATTRIBUTES = {
    "strength": 10,
    "dexterity": 12,
    "constitution": 11,
    "intelligence": 10,
    "wisdom": 10,
    "charisma": 9,
}


def _actor(id: str, name: str, **fields: object) -> Actor:
    return Actor.model_validate(
        {"id": id, "name": name, "health": 20, "attributes": ATTRIBUTES} | fields
    )


def small_state() -> GameState:
    now = GameTime(day_index=2, minute=600)
    effect = StatusEffect(
        id="warmed",
        name="Warmed",
        description="Warm and loose.",
        attributes=[EffectModifier(target="dexterity", amount=1)],
        remaining_minutes=30,
    )
    things = [
        Thing(
            id="sword",
            name="Sword",
            gear_slot="hands",
            attribute_bonuses={"strength": 1},
            module_slots=[ModuleSlot(type="crystal"), ModuleSlot(type="crystal")],
            installed_module_ids=["ember-crystal"],
            value=12,
            weight=1.5,
        ),
        Thing(id="ember-crystal", name="Ember Crystal", module_type="crystal"),
        Thing(id="eye", name="Optic Implant", implant_slot="ocular"),
        Thing(id="tea", name="Tea", effects_on_target=[effect]),
        Thing(
            id="chest",
            name="Chest",
            kind=ThingKind.SCENERY,
            is_container=True,
            requires_check_to_open=True,
            contents={"coin-pouch": 1},
            content_seeds=[ContainerSeed(name="Old map")],
        ),
        Thing(id="coin-pouch", name="Coin Pouch"),
    ]
    return GameState(
        language="en",
        world=WorldProfile(
            id="ember-world",
            name="Ember World",
            module_label="Crystal",
            module_slot_types=[ModuleSlotType(id="crystal", label="Crystal")],
        ),
        calendar=Calendar(
            year_name="Common Era",
            months=[Month(name="Frost", days=30, season=0), Month(name="Thaw", days=30, season=1)],
            weekdays=["Oneday", "Twoday"],
            seasons=[
                Season(name="Winter", start_month=0, start_day=1),
                Season(name="Spring", start_month=1, start_day=1),
            ],
            holidays=[Holiday(name="New Year", month=0, day=1)],
        ),
        time=now,
        rng=Rng.from_seed(42),
        player_id="hero",
        actors={
            "hero": _actor(
                "hero",
                "Hero",
                location_id="square",
                inventory={"sword": 1, "ember-crystal": 1, "eye": 1, "tea": 3},
                gear={"right-hand": "sword"},
                implants={"ocular": ["eye"]},
                party_member_ids=["mira"],
                spells=[
                    Spell(
                        id="spark",
                        name="Spark",
                        description="A small spark.",
                        mana_usage=ManaUsage.LOW,
                        effect_summary="Lights a fire.",
                    )
                ],
                status_effects=[effect],
                need_bars={"food": 800.0},
                faction_standings={"hearth": 5},
            ),
            "mira": _actor(
                "mira",
                "Mira",
                is_npc=True,
                location_id="square",
                faction_id="hearth",
                dispositions={"hero": {"trust": 16}},
                relationships={"hero": "friendly cook"},
                abilities=[Ability(name="Stove Mastery", type="Passive")],
                pending_abilities={4: [Ability(name="Cold Tolerance", level=4)]},
                personality=Personality(goals=["Feed the village"]),
                skills={"charm": 13},
            ),
        },
        things={t.id: t for t in things},
        locations={
            "square": Location(
                id="square",
                name="Square",
                region_id="village",
                visited=True,
                last_visited=now,
                things={"chest": 1},
                controlling_faction_id="hearth",
            ),
            "kitchen": Location(id="kitchen", name="Kitchen", region_id="village"),
            "store-door": Location(
                id="store-door",
                name="Store Door",
                region_id="village",
                is_stub=True,
                stub=StubInfo(origin_location_id="square", region_stub_id="store"),
            ),
            "cellar": Location(id="cellar", name="Cellar", region_id="cellars"),
        },
        regions={
            "village": Region(id="village", name="Village", entrance_location_id="square"),
            "cellars": Region(id="cellars", name="Cellars", parent_region_id="village"),
        },
        region_stubs={
            "store": RegionStub(
                id="store",
                name="Store Interior",
                relation=RegionRelation.WITHIN,
                source_region_id="village",
                parent_region_id="village",
                entrance_stub_id="store-door",
                exit_location_id="square",
            )
        },
        exits={
            "e1": Exit(
                id="e1", from_location_id="square", to_location_id="kitchen", name="Kitchen"
            ),
            "e2": Exit(id="e2", from_location_id="kitchen", to_location_id="square", name="Square"),
            "e3": Exit(
                id="e3", from_location_id="square", to_location_id="store-door", name="Store"
            ),
            "e4": Exit(
                id="e4",
                from_location_id="kitchen",
                to_location_id="cellar",
                name="Trapdoor",
                bidirectional=False,
                travel_minutes=2,
            ),
        },
        factions={
            "hearth": Faction(
                id="hearth",
                name="Hearth",
                relations={"guild": FactionRelation(status="allied")},
                reputation_tiers=[ReputationTier(threshold=-60, label="Outcast")],
            ),
            "guild": Faction(id="guild", name="Guild"),
        },
        skills=SkillRegistry.default().skills,
        quests={
            "broth": Quest(
                id="broth",
                name="Broth",
                giver_id="mira",
                objectives=[Objective(id="obj-1", description="Make 50 bowls")],
                rewards=QuestRewards(
                    currency=5,
                    faction_reputation={"hearth": 5},
                    dispositions=[
                        QuestDispositionReward(
                            actor_id="mira",
                            changes=[QuestDispositionChange(type="trust", intensity=2)],
                        )
                    ],
                ),
            )
        },
        trackers={
            "noon": Tracker(
                id="noon",
                name="Noon",
                kind=TrackerKind.COUNTDOWN,
                updated=now,
                until=now.plus(120),
            ),
            "bowls": Tracker(
                id="bowls", name="Bowls", kind=TrackerKind.PROGRESS, updated=now, value=0, total=50
            ),
        },
        scheduled_events={
            "bell": ScheduledEvent(
                id="bell",
                event="The bell rings.",
                location_id="square",
                due=now.plus(30),
                created=now,
            )
        },
        mystery_boxes={"stranger": MysteryBox(id="stranger", name="The Stranger")},
        mystery_threads={
            "arrival": MysteryThread(id="arrival", name="Arrival", box_ids=["stranger"])
        },
        history=[
            HistoryEntry(
                id="h-1",
                role=Role.ASSISTANT,
                kind="player-action",
                content="You arrive.",
                location_id="square",
                time=now,
                created_at=datetime(2026, 10, 12, tzinfo=UTC),
            )
        ],
        scenes=[
            SceneSummary(
                start_entry_id="h-1",
                end_entry_id="h-1",
                summary="Arrival.",
                quotes=[Quote(character="Mira", text="Welcome.")],
            )
        ],
    )
