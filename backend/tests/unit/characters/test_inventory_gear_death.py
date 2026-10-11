import pytest

from app.domain.characters.actor import (
    Actor,
    CharacterRules,
    finalize_turn,
    incapacitate,
    kill,
    max_health,
    new_actor,
    preserve_health_ratio,
    regenerate_health,
    revive,
)
from app.domain.characters.gear import default_gear_slots, equip, equipped_items, unequip
from app.domain.characters.inventory import Inventory, adjust_currency, merge, split, transfer
from app.domain.characters.skills import SkillRegistry
from app.domain.errors import RuleViolation
from app.domain.rules.dice import Rng

RULES = CharacterRules(base_health_per_level=10)


def hero(**inventory: int) -> Actor:
    actor = new_actor(RULES, SkillRegistry(), id="hero", name="Hero")
    actor.inventory = {k.replace("_", "-"): v for k, v in inventory.items()}
    return actor


def code(exc: pytest.ExceptionInfo[RuleViolation]) -> str:
    return exc.value.code


# --- FP-042 inventory ---------------------------------------------------------------


@pytest.mark.feature("FP-042")
def test_transfer_whole_and_partial_stacks() -> None:
    source: Inventory = {"arrow": 10, "sword": 1}
    target: Inventory = {}
    transfer(source, target, "sword", equipped=frozenset())
    assert (source, target) == ({"arrow": 10}, {"sword": 1})
    transfer(source, target, "arrow", 3, new_id="arrow-2")
    assert (source, target) == ({"arrow": 7}, {"sword": 1, "arrow-2": 3})


@pytest.mark.feature("FP-042")
@pytest.mark.parametrize(
    ("item", "count", "new_id", "equipped", "expected"),
    [
        ("ghost", None, None, frozenset(), "item_not_found"),
        ("arrow", 0, None, frozenset(), "invalid_quantity"),
        ("arrow", 11, None, frozenset(), "invalid_quantity"),
        ("arrow", 3, None, frozenset(), "new_id_required"),
        ("arrow", 3, "sword", frozenset(), "item_exists"),
        ("arrow", None, None, frozenset({"arrow"}), "item_equipped"),
    ],
)
def test_invalid_transfers_change_nothing(
    item: str, count: int | None, new_id: str | None, equipped: frozenset[str], expected: str
) -> None:
    source: Inventory = {"arrow": 10}
    target: Inventory = {"sword": 1}
    with pytest.raises(RuleViolation) as info:
        transfer(source, target, item, count, new_id=new_id, equipped=equipped)
    assert code(info) == expected
    assert (source, target) == ({"arrow": 10}, {"sword": 1})


@pytest.mark.feature("FP-042")
def test_split_and_merge() -> None:
    inv: Inventory = {"arrow": 10}
    split(inv, "arrow", 4, "arrow-b")
    assert inv == {"arrow": 6, "arrow-b": 4}
    for qty in (0, 6):
        with pytest.raises(RuleViolation):
            split(inv, "arrow", qty, "arrow-c")
    with pytest.raises(RuleViolation):
        split(inv, "arrow", 1, "arrow-b")
    merge(inv, "arrow", "arrow-b")
    assert inv == {"arrow": 10}
    with pytest.raises(RuleViolation):
        merge(inv, "arrow", "arrow")


@pytest.mark.feature("FP-042")
def test_currency_never_goes_negative() -> None:
    assert adjust_currency(10, -10) == 0
    assert adjust_currency(10, 5) == 15
    with pytest.raises(RuleViolation) as info:
        adjust_currency(10, -11)
    assert code(info) == "insufficient_funds"


@pytest.mark.feature("FP-042")
def test_property_item_quantities_are_conserved() -> None:
    rng = Rng.from_seed(42)
    inventories: list[Inventory] = [{"a": 20, "b": 5}, {"c": 7}, {}]
    total = 32
    next_id = 0
    for _ in range(2000):
        next_id += 1
        src = inventories[rng.randint(0, 2)]
        dst = inventories[rng.randint(0, 2)]
        op = rng.randint(0, 2)
        ids = sorted(src)
        snapshot = [dict(i) for i in inventories]
        try:
            item = ids[rng.randint(0, len(ids) - 1)] if ids else "missing"
            count = rng.randint(0, 25)
            if op == 0 and src is not dst:
                transfer(src, dst, item, count, new_id=f"s{next_id}")
            elif op == 1:
                split(src, item, count, f"s{next_id}")
            elif len(ids) > 1:
                merge(src, ids[0], ids[-1])
        except RuleViolation:
            assert inventories == snapshot  # failed operations change nothing
        assert sum(sum(i.values()) for i in inventories) == total
        assert all(count >= 1 for i in inventories for count in i.values())


# --- FP-043 gear --------------------------------------------------------------------


@pytest.mark.feature("FP-043")
def test_thirteen_slot_types_and_seventeen_slots() -> None:
    slots = default_gear_slots()
    assert len(slots) == 17
    assert len({s.type for s in slots.values()}) == 13
    assert slots["right-hand"].type == "hands"


@pytest.mark.feature("FP-043")
def test_equip_fills_free_slots_then_replaces_the_first() -> None:
    actor = hero(sword=1, dagger=1, axe=1)
    assert equip(actor, "sword", "hands") == "right-hand"
    assert equip(actor, "dagger", "hands") == "left-hand"
    assert equip(actor, "axe", "hands") == "right-hand"
    assert actor.gear == {"right-hand": "axe", "left-hand": "dagger"}


@pytest.mark.feature("FP-043")
def test_an_item_occupies_one_slot_and_can_be_unequipped() -> None:
    actor = hero(ring=1)
    equip(actor, "ring", "ring")
    equip(actor, "ring", "ring", slot="ring-2")
    assert actor.gear == {"ring-2": "ring"}
    assert equipped_items(actor) == {"ring"}
    assert unequip(actor, "ring") and actor.gear == {}
    assert not unequip(actor, "ring")


@pytest.mark.feature("FP-043")
@pytest.mark.parametrize(
    ("item", "slot_type", "slot", "expected"),
    [
        ("ghost", "hands", None, "item_not_found"),
        ("sword", "tail", None, "not_equippable"),
        ("sword", "hands", "tail-slot", "unknown_slot"),
        ("sword", "hands", "head", "incompatible_slot"),
    ],
)
def test_invalid_equips_raise_typed_errors(
    item: str, slot_type: str, slot: str | None, expected: str
) -> None:
    actor = hero(sword=1)
    with pytest.raises(RuleViolation) as info:
        equip(actor, item, slot_type, slot)
    assert code(info) == expected
    assert actor.gear == {}


@pytest.mark.feature("FP-043")
def test_equipped_items_cannot_be_moved() -> None:
    actor = hero(sword=1)
    equip(actor, "sword", "hands")
    with pytest.raises(RuleViolation) as info:
        transfer(actor.inventory, {}, "sword", equipped=equipped_items(actor))
    assert code(info) == "item_equipped"


@pytest.mark.feature("FP-043")
def test_gear_changes_keep_the_health_ratio() -> None:
    actor = hero()
    actor.health = 10
    preserve_health_ratio(actor, 20, 30)
    assert actor.health == 15


# --- FP-037 death and incapacitation ------------------------------------------------


@pytest.mark.feature("FP-037")
def test_death_drops_inventory_clears_gear_and_starts_the_corpse_countdown() -> None:
    actor = hero(sword=1, arrow=5)
    equip(actor, "sword", "hands")
    dropped = kill(actor)
    assert dropped == {"sword": 1, "arrow": 5}
    assert (actor.is_dead, actor.health, actor.inventory, actor.gear) == (True, 0, {}, {})
    assert actor.corpse_countdown == 5
    assert [finalize_turn(actor) for _ in range(5)] == [False] * 4 + [True]


@pytest.mark.feature("FP-037")
def test_party_members_persist_when_dead() -> None:
    actor = hero()
    kill(actor, in_player_party=True)
    assert actor.persist_when_dead and actor.corpse_countdown is None
    assert not finalize_turn(actor)


@pytest.mark.feature("FP-037")
def test_incapacitation_keeps_health() -> None:
    actor = hero()
    actor.health = 12
    incapacitate(actor)
    assert (actor.is_incapacitated, actor.is_dead, actor.health) == (True, False, 12)
    kill(actor)
    with pytest.raises(RuleViolation):
        incapacitate(actor)


@pytest.mark.feature("FP-037")
def test_the_dead_do_not_regenerate_and_revive_clears_everything() -> None:
    actor = hero()
    kill(actor)
    assert regenerate_health(actor, RULES, 10_000) == 0
    revive(actor)  # BUG-11: legacy /heal left "Deceased" behind
    assert (actor.is_dead, actor.is_incapacitated, actor.corpse_countdown) == (False, False, None)
    assert actor.health == 1
    assert regenerate_health(actor, RULES, 10_000) > 0
    assert actor.health == max_health(actor, RULES)
