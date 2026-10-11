"""Inventory quantities and currency (FP-042, quantity logic only; item models follow in B2).

Source: `Player.js` (`adjustCurrency`), `api.js` `/api/things/:id/give|drop|split-stack|
merge-stacks`. An inventory maps item id -> stack count (>= 1). Every operation either
applies completely or raises before changing anything, and never creates or loses items.
"""

from app.domain.errors import RuleViolation

Inventory = dict[str, int]


def _count(inventory: Inventory, item_id: str) -> int:
    if item_id not in inventory:
        raise RuleViolation("item_not_found", f"item {item_id!r} is not in this inventory")
    return inventory[item_id]


def _check_new_id(inventory: Inventory, new_id: str) -> None:
    if new_id in inventory:
        raise RuleViolation("item_exists", f"item {new_id!r} already exists")


def transfer(
    source: Inventory,
    target: Inventory,
    item_id: str,
    count: int | None = None,
    *,
    new_id: str | None = None,
    equipped: frozenset[str] = frozenset(),
) -> None:
    """Move a whole stack (keeps its id) or part of it (needs `new_id` for the split-off
    stack). Equipped items must be unequipped first (legacy rejects them too)."""
    available = _count(source, item_id)
    if item_id in equipped:
        raise RuleViolation("item_equipped", f"unequip {item_id!r} before moving it")
    count = available if count is None else count
    if not 1 <= count <= available:
        raise RuleViolation("invalid_quantity", f"quantity must be 1..{available}, got {count}")
    moved_id = item_id if count == available else new_id
    if moved_id is None:
        raise RuleViolation("new_id_required", "a partial transfer needs an id for the new stack")
    _check_new_id(target, moved_id)
    if count == available:
        del source[item_id]
    else:
        source[item_id] = available - count
    target[moved_id] = count


def split(inventory: Inventory, item_id: str, quantity: int, new_id: str) -> None:
    available = _count(inventory, item_id)
    if not 1 <= quantity < available:
        raise RuleViolation("invalid_quantity", f"split quantity must be 1..{available - 1}")
    _check_new_id(inventory, new_id)
    inventory[item_id] = available - quantity
    inventory[new_id] = quantity


def merge(inventory: Inventory, target_id: str, source_id: str) -> None:
    """Add `source_id`'s count onto `target_id`. The caller ensures both are the same kind."""
    if target_id == source_id:
        raise RuleViolation("invalid_merge", "cannot merge a stack with itself")
    amount = _count(inventory, source_id)
    _count(inventory, target_id)
    inventory[target_id] += amount
    del inventory[source_id]


def adjust_currency(current: int, delta: int) -> int:
    """New balance; spending more than available is rejected (legacy silently clamped to 0)."""
    if current + delta < 0:
        raise RuleViolation("insufficient_funds", f"balance {current} cannot pay {-delta}")
    return current + delta
