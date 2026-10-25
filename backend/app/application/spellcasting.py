"""Casting a learned spell (FP-182), for the player's action and the NPC turns alike: the cost
is paid from the caster's mana before anything else happens; without enough, the spell fails."""

from pydantic import BaseModel

from app.ai.proposals import apply_all
from app.domain.characters.spells import spell_cost
from app.domain.commands import SpendNeed
from app.domain.ids import Id
from app.domain.naming import normalize
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState


class SpellCast(BaseModel):
    """FP-182: the cost is paid before the narration; `cast` is false without the mana."""

    spell_id: Id
    name: str
    effect_summary: str
    cost: float
    cast: bool


def cast(
    state: GameState, caster_id: str, name: str, rules: CampaignRules, notes: list[str]
) -> tuple[GameState, SpellCast | None]:
    """None (with a note) when the caster does not know the spell."""
    caster = state.actors[caster_id]
    known = [s for s in caster.spells if normalize(s.name) == normalize(name)]
    if len(known) != 1:
        notes.append(f"spell {name!r} is not known")
        return state, None
    spell = known[0]
    cost = spell_cost(spell, rules.spells, caster.level)
    enough = caster.need_bars.get(rules.spells.need_bar, 0) >= cost
    if not enough:
        notes.append(f"not enough {rules.spells.need_bar} for {spell.name!r} (costs {cost:g})")
    else:
        spend = SpendNeed(actor_id=caster.id, bar_id=rules.spells.need_bar, amount=cost)
        state = apply_all(state, [spend], rules)
    return state, SpellCast(
        spell_id=spell.id,
        name=spell.name,
        effect_summary=spell.effect_summary,
        cost=cost,
        cast=enough,
    )
