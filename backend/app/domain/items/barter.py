"""Barter (FP-084, BUG-12). Source: `api.js` `createBarterSession`, `validateBarterTransaction`,
`applyBarterTransaction`, `buildBarterCurrencySettlement`, `resolveBarterHaggleCheck`,
`refreshNpcBarterStockIfNeeded`, config `barter`.

Prices come from the AI; everything else is rules: which offers exist, how much may change
hands, who pays what. Sessions are part of the game state, so they survive save and reload
(legacy kept them in memory, BUG-12).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.domain.characters.actor import Actor
from app.domain.errors import RuleViolation
from app.domain.fields import Count, Text
from app.domain.ids import Id
from app.domain.naming import normalize
from app.domain.rules.dice import Rng
from app.domain.world.time import GameTime

HAGGLE_SKILL_HINTS = (  # legacy `getHaggleSkillValue`, in its order of preference
    "barter",
    "haggle",
    "mercantile",
    "merchant",
    "trade",
    "negotiation",
    "persuasion",
    "diplomacy",
    "deception",
    "charm",
    "intimidation",
)


class BarterRules(BaseModel):
    """Legacy `config.default.yaml` `barter`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_new_stock: int = Field(16, ge=0)
    refresh_min_fraction: float = Field(1 / 3, ge=0, le=1)
    refresh_max_fraction: float = Field(2 / 3, ge=0, le=1)
    refusal_minutes: int = Field(1440, ge=1)
    session_minutes: int = Field(60, ge=1)


class HaggleLine(BaseModel):
    speaker: Text
    text: Text


class BarterSession(BaseModel):
    id: Id
    npc_id: Id
    expires: GameTime
    buys: dict[Id, int] = {}  # the player's thing -> what the merchant pays per unit
    sells: dict[Id, int] = {}  # the merchant's thing -> what it costs per unit
    haggle_history: list[HaggleLine] = []


class Line(BaseModel):
    thing_id: Id
    count: Count = 1


class Settlement(BaseModel):
    player_pays: int = 0
    merchant_pays: int = 0
    shortfall: int = 0  # what the merchant could not pay (accepted by the player)


def settle(
    session: BarterSession,
    player: Actor,
    merchant: Actor,
    gives: list[Line],
    takes: list[Line],
    *,
    accept_shortfall: bool,
) -> Settlement:
    """Legacy `validateBarterTransaction` + `buildBarterCurrencySettlement`."""
    if not gives and not takes:
        raise RuleViolation("empty_trade", "a trade needs at least one item")
    for lines in (gives, takes):
        if len({line.thing_id for line in lines}) != len(lines):
            raise RuleViolation("duplicate_id", "each item only once per side")
    received = 0
    for line in gives:
        if line.thing_id not in session.buys:
            raise RuleViolation("not_wanted", f"the merchant does not buy {line.thing_id!r}")
        if player.inventory.get(line.thing_id, 0) < line.count:
            raise RuleViolation("invalid_quantity", f"not enough {line.thing_id!r} to sell")
        received += session.buys[line.thing_id] * line.count
    paid = 0
    for line in takes:
        if line.thing_id not in session.sells:
            raise RuleViolation("not_for_sale", f"{line.thing_id!r} is not for sale")
        stock = merchant.inventory.get(line.thing_id, 0) + merchant.trade_inventory.get(
            line.thing_id, 0
        )
        if stock < line.count:
            raise RuleViolation("invalid_quantity", f"not enough {line.thing_id!r} for sale")
        paid += session.sells[line.thing_id] * line.count
    net = paid - received
    if net > player.currency:
        raise RuleViolation(
            "insufficient_funds", f"the trade costs {net}, the player has {player.currency}"
        )
    if net >= 0:
        return Settlement(player_pays=net)
    owed = -net
    if owed <= merchant.currency:
        return Settlement(merchant_pays=owed)
    if not accept_shortfall:
        raise RuleViolation(
            "merchant_insufficient_funds", f"the merchant can pay {merchant.currency} of {owed}"
        )
    return Settlement(merchant_pays=merchant.currency, shortfall=owed - merchant.currency)


def haggle_skill(actor: Actor, labels: dict[str, str]) -> int:
    """Best preferred trade skill, else the best skill at all (legacy). `labels`: skill id ->
    label, matched by English fragment because the skill names are English game data."""
    preferred = [
        value
        for skill_id, value in actor.skills.items()
        if any(h in normalize(labels.get(skill_id, skill_id)) for h in HAGGLE_SKILL_HINTS)
    ]
    return max(preferred, default=max(actor.skills.values(), default=0))


class HaggleCheck(BaseModel):
    player_roll: int
    merchant_roll: int
    player_total: int
    merchant_total: int
    margin: int
    outcome: str  # major_success, success, failure, major_failure


def haggle_check(player_skill: int, merchant_skill: int, rng: Rng) -> HaggleCheck:
    """Legacy `resolveBarterHaggleCheck`: d20 + skill against d20 + skill; ±10 is major."""
    player_roll, merchant_roll = rng.randint(1, 20), rng.randint(1, 20)
    margin = (player_roll + player_skill) - (merchant_roll + merchant_skill)
    if margin >= 10:
        outcome = "major_success"
    elif margin >= 0:
        outcome = "success"
    elif margin <= -10:
        outcome = "major_failure"
    else:
        outcome = "failure"
    return HaggleCheck(
        player_roll=player_roll,
        merchant_roll=merchant_roll,
        player_total=player_roll + player_skill,
        merchant_total=merchant_roll + merchant_skill,
        margin=margin,
        outcome=outcome,
    )


def stock_to_drop(merchant: Actor, now: GameTime, rules: BarterRules, rng: Rng) -> list[str] | None:
    """Daily refresh: None when the stock is fresh; else the stacks that go (a random third
    to two thirds, legacy), and new stock is generated. The first trade generates stock too."""
    updated = merchant.barter_stock_updated
    if updated is not None and now.total_minutes - updated.total_minutes < 1440:
        return None
    if updated is None:
        return []
    stock = sorted(merchant.trade_inventory)
    span = rules.refresh_max_fraction - rules.refresh_min_fraction
    fraction = rules.refresh_min_fraction + span * rng.randint(0, 1000) / 1000
    drop = int(len(stock) * fraction)
    for i in range(len(stock) - 1, 0, -1):  # Fisher-Yates with the campaign RNG
        j = rng.randint(0, i)
        stock[i], stock[j] = stock[j], stock[i]
    return stock[:drop]
