"""Where a thing is and what the player can reach (FP-081, FP-082, FP-083). Source: `api.js`
`resolveThingContainerContext`, `collectPlayerInventoryCraftingThingIds`,
`collectLocationCraftingThingIds`, `validateItemCombinerMergeSet`.

Things in the player's inventory, at the player's location, and inside containers held by
either (at any depth) are within reach.
"""

from app.domain.characters.gear import equipped_items
from app.domain.commands import Holder, holder_of
from app.domain.errors import RuleViolation
from app.domain.state import GameState


def outermost(state: GameState, holder: Holder) -> Holder:
    """The actor or location a (possibly nested) container belongs to."""
    seen: set[str] = set()
    while holder.kind == "container" and holder.id not in seen:
        seen.add(holder.id)
        holder = holder_of(state, holder.id)
    return holder


def scene_of(state: GameState, holder: Holder) -> str | None:
    """The location a holder is at."""
    top = outermost(state, holder)
    if top.kind in ("actor", "trade"):
        return state.actors[top.id].location_id
    return top.id if top.kind == "location" else None


def reach(state: GameState, thing_id: str) -> Holder:
    """The holder of a thing the player can reach; raises `not_reachable` otherwise."""
    holder = holder_of(state, thing_id)
    top = outermost(state, holder)
    player = state.actors[state.player_id]
    if top == Holder(kind="actor", id=player.id) or top == Holder(
        kind="location", id=player.location_id or ""
    ):
        return holder
    raise RuleViolation("not_reachable", f"{thing_id!r} is not within reach")


def usable(state: GameState, thing_id: str) -> Holder:
    """Reachable, not equipped and, if a container, empty (crafting inputs, stacks)."""
    holder = reach(state, thing_id)
    thing = state.things[thing_id]
    if holder.kind == "actor" and thing_id in equipped_items(state.actors[holder.id]):
        raise RuleViolation("equipped", f"{thing.name!r} must be unequipped first")
    if thing.is_container and thing.contents:
        raise RuleViolation("not_empty", f"{thing.name!r} must be emptied first")
    if thing.installed_module_ids:
        raise RuleViolation("has_modules", f"remove the modules of {thing.name!r} first")
    return holder
