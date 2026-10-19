import pytest

from app.ai.schemas.crafting import CraftedThing
from app.application.crafting_service import created_thing
from app.domain.items.rarity import max_attribute_bonus, scale_attribute_bonuses
from app.domain.items.thing import ThingKind
from app.domain.rules.dice import Rng


@pytest.mark.feature("FP-080")
@pytest.mark.parametrize(
    ("rarity", "level", "expected"),
    [
        ("Common", 1, 3),  # (4 + 1) * 0.5 * 1 + 0 = 2.5, away from zero
        ("Junk", 1, 1),  # 5 * 0.5 * 0.75 - 1 = 0.875
        ("Rare", 6, 8),  # 10 * 0.5 * 1.2 + 2
        ("Artifact", 10, 16),  # 14 * 0.5 * 1.5 + 5 = 15.5
        (None, 1, 3),  # unknown or missing: like common
        ("Homebrew", 1, 3),
    ],
)
def test_the_highest_bonus_follows_rarity_and_level_like_legacy(
    rarity: str | None, level: int, expected: int
) -> None:
    assert max_attribute_bonus(rarity, level) == expected


@pytest.mark.feature("FP-080")
def test_raw_bonuses_from_minus_four_to_four_are_scaled_away_from_zero() -> None:
    raw = {"strength": 4, "dexterity": 1, "wisdom": -2, "charisma": 0}
    assert scale_attribute_bonuses(raw, "Rare", 1) == {
        "strength": 5,  # (4 + 1) * 0.6 + 2 = 5 is the most, raw 4 of 4
        "dexterity": 2,
        "wisdom": -3,
    }  # charisma 0 is dropped
    assert scale_attribute_bonuses(raw, "Legendary", 10)["strength"] == 14  # 14*0.7+4


@pytest.mark.feature("FP-080")
def test_rarer_items_keep_more_of_the_proposed_bonuses() -> None:
    raw = {a: 2 for a in ("strength", "dexterity", "constitution", "wisdom", "charisma", "luck")}
    most = {
        r: len(scale_attribute_bonuses(raw, r, 5))
        for r in ("Junk", "Common", "Uncommon", "Rare", "Epic", "Legendary", "Artifact")
    }
    assert most == {
        "Junk": 2,
        "Common": 2,
        "Uncommon": 3,
        "Rare": 4,
        "Epic": 5,
        "Legendary": 6,
        "Artifact": 6,
    }
    rng = Rng(state=7)
    for rarity, (low, high) in {"Junk": (0, 2), "Rare": (2, 4), "Artifact": (5, 6)}.items():
        counts = {len(scale_attribute_bonuses(raw, rarity, 5, rng)) for _ in range(60)}
        assert counts == set(range(low, high + 1)), rarity  # rolled within the legacy range
    kept = scale_attribute_bonuses(raw, "Uncommon", 5)
    assert list(kept) == ["strength", "dexterity", "constitution"]  # most fitting first


@pytest.mark.feature("FP-080")
def test_crafted_gear_is_scaled_by_its_rarity_and_scenery_gets_nothing() -> None:
    plan = CraftedThing(
        name="Fine Blade",
        description="Folded steel.",
        gear_slot="hands",
        rarity="rare",
        attribute_bonuses={"strength": 4, "luck": -1},
    )
    blade = created_thing(plan, "fine-blade", 6, ThingKind.ITEM)
    assert blade.rarity == "Rare" and blade.attribute_bonuses == {"strength": 8, "luck": -2}
    assert created_thing(plan, "statue", 6, ThingKind.SCENERY).attribute_bonuses == {}
