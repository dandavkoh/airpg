"""Barter and haggling (FP-084, BUG-12). The fixture: the trader Tom at the square with 40
coins, a lantern in his barter stock; the hero holds tea x3 and 10 coins."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.ai.fake import FakeGateway
from app.application.barter_service import Barter
from app.domain.errors import RuleViolation
from app.domain.items.barter import Line, haggle_check, stock_to_drop
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState, invariant_violations
from app.persistence.repository import JsonCampaignRepository
from tests import scripts
from tests.factories import small_state

pytestmark = pytest.mark.anyio
RULES = CampaignRules()
NOW = datetime(2026, 10, 13, tzinfo=UTC)


def _state() -> GameState:
    state = small_state()
    tom = state.actors["mira"].model_copy(
        update={
            "id": "tom",
            "name": "Tom",
            "dispositions": {},
            "relationships": {},
            "faction_id": None,
            "currency": 40,
            "inventory": {},
        },
        deep=True,
    )
    state.actors["tom"] = tom
    state.things["lantern"] = Thing(id="lantern", name="Lantern", value=8)
    tom.trade_inventory = {"lantern": 1}
    tom.barter_stock_updated = state.time  # fresh stock: no refresh on the first trade
    state.actors["hero"].currency = 10
    return state


def prices(
    buys: dict[str, int] | None = None,
    sells: dict[str, int] | None = None,
    **extra: Any,
) -> str:
    return scripts.dumps(
        {
            "buys": [
                {"thing_id": k, "unit_price": v}
                for k, v in ({"tea": 2} if buys is None else buys).items()
            ],
            "sells": [
                {"thing_id": k, "unit_price": v}
                for k, v in ({"lantern": 9} if sells is None else sells).items()
            ],
        }
        | extra
    )


def barter(*answers: str) -> tuple[Barter, FakeGateway]:
    fake = FakeGateway({"barter": list(answers)})
    return Barter(lambda: fake, RULES, lambda: NOW), fake


@pytest.mark.feature("FP-084")
async def test_a_trade_is_priced_settled_atomically_and_ends_the_session() -> None:
    service, _ = barter(prices())
    state, session = await service.start(_state(), "tom")
    assert [(o.thing.id, o.unit_price) for o in session.buys] == [("tea", 2)]
    assert [(o.thing.id, o.unit_price) for o in session.sells] == [("lantern", 9)]
    after, result = service.commit(
        state,
        session.session_id,
        [Line(thing_id="tea", count=2)],
        [Line(thing_id="lantern")],
        accept_shortfall=False,
    )
    hero, tom = after.actors["hero"], after.actors["tom"]
    assert result.settlement.player_pays == 5  # 9 - 2 x 2
    assert (hero.currency, tom.currency) == (5, 45)
    assert hero.inventory["lantern"] == 1 and hero.inventory["tea"] == 1
    assert sum(tom.trade_inventory[i] for i in result.received_by_merchant) == 2
    assert after.barter_sessions == {} and invariant_violations(after) == []
    assert after.history[-1].kind == "trade"


@pytest.mark.feature("FP-084")
async def test_no_currency_below_zero_and_merchant_shortfall_needs_consent() -> None:
    service, _ = barter(prices(sells={"lantern": 50}, buys={"tea": 20}))
    state, session = await service.start(_state(), "tom")
    with pytest.raises(RuleViolation, match="costs 50"):  # the player has 10
        service.commit(
            state, session.session_id, [], [Line(thing_id="lantern")], accept_shortfall=False
        )
    with pytest.raises(RuleViolation) as caught:  # 60 owed, Tom has 40
        service.commit(
            state, session.session_id, [Line(thing_id="tea", count=3)], [], accept_shortfall=False
        )
    assert caught.value.code == "merchant_insufficient_funds"
    after, result = service.commit(
        state, session.session_id, [Line(thing_id="tea", count=3)], [], accept_shortfall=True
    )
    assert (result.settlement.merchant_pays, result.settlement.shortfall) == (40, 20)
    assert (after.actors["hero"].currency, after.actors["tom"].currency) == (50, 0)


@pytest.mark.feature("FP-084")
@pytest.mark.parametrize(
    ("gives", "takes", "code"),
    [
        ([Line(thing_id="sword")], [], "not_wanted"),
        ([Line(thing_id="tea", count=4)], [], "invalid_quantity"),
        ([], [Line(thing_id="tea")], "not_for_sale"),
        ([], [], "empty_trade"),
    ],
)
async def test_invalid_trades_change_nothing(
    gives: list[Line], takes: list[Line], code: str
) -> None:
    service, _ = barter(prices())
    state, session = await service.start(_state(), "tom")
    with pytest.raises(RuleViolation) as caught:
        service.commit(state, session.session_id, gives, takes, accept_shortfall=False)
    assert caught.value.code == code


@pytest.mark.feature("FP-084")
async def test_bug12_a_session_survives_save_and_reload_and_then_expires(tmp_path: Path) -> None:
    service, _ = barter(prices())
    state, session = await service.start(_state(), "tom")
    repo = JsonCampaignRepository(tmp_path)
    repo.create("c", "Trade", state)
    _, loaded = repo.load("c")
    assert loaded.barter_sessions == state.barter_sessions
    after, _ = service.commit(
        loaded, session.session_id, [Line(thing_id="tea")], [], accept_shortfall=False
    )
    assert after.actors["hero"].currency == 12
    late = loaded.model_copy(deep=True)
    late.time = late.time.plus(61)
    with pytest.raises(RuleViolation, match="expired"):
        service.commit(late, session.session_id, [Line(thing_id="tea")], [], accept_shortfall=False)


@pytest.mark.feature("FP-084")
async def test_haggling_rolls_reprices_and_a_refusal_ends_trading_for_a_day() -> None:
    service, fake = barter(
        prices(),
        prices(sells={"lantern": 7}, haggle_response="Seven, and not a coin less."),
        prices(continue_trading=False, haggle_response="Out of my shop!"),
    )
    state, session = await service.start(_state(), "tom")
    state, haggled = await service.haggle(state, session.session_id, "Five coins?")
    assert haggled.check is not None and haggled.response == "Seven, and not a coin less."
    assert [o.unit_price for o in haggled.sells] == [7]
    assert "<playerOffer>Five coins?</playerOffer>" in fake.requests[1].messages[0].content
    assert [h.kind for h in state.history[-2:]] == ["barter-haggle", "barter-haggle"]
    state, refused = await service.haggle(state, session.session_id, "Three!")
    assert refused.refused and state.barter_sessions == {}
    with pytest.raises(RuleViolation, match="not willing"):
        await service.start(state, "tom")
    tomorrow = state.model_copy(update={"time": state.time.plus(1440)})
    service2, _ = barter(prices(merchant_currency=40))  # a day later the stock refreshes
    assert (await service2.start(tomorrow, "tom"))[1].sells  # willing again


@pytest.mark.feature("FP-084")
def test_haggle_check_follows_the_legacy_margins() -> None:
    first = haggle_check(5, 3, Rng.from_seed(4))
    assert first == haggle_check(5, 3, Rng.from_seed(4))  # seeded
    assert first.margin == first.player_total - first.merchant_total
    outcomes = {haggle_check(p, 0, Rng.from_seed(s)).outcome for p in (0, 30) for s in range(40)}
    assert outcomes == {"major_success", "success", "failure", "major_failure"}


@pytest.mark.feature("FP-084")
async def test_stock_refreshes_once_a_day() -> None:
    state = _state()
    tom = state.actors["tom"]
    assert stock_to_drop(tom, state.time, RULES.barter, Rng.from_seed(1)) is None  # fresh
    for i in range(6):
        state.things[f"nail-{i}"] = Thing(id=f"nail-{i}", name=f"Nail {i}")
        tom.trade_inventory[f"nail-{i}"] = 1
    later = state.time.plus(1440)
    dropped = stock_to_drop(tom, later, RULES.barter, Rng.from_seed(1))
    assert dropped is not None and 2 <= len(dropped) <= 4  # a third to two thirds of 7
    state.time = later
    stock = {"name": "Brass Hinge", "description": "Shiny.", "count": 2, "unit_price": 3}
    service, _ = barter(prices(new_stock=[stock], merchant_currency=70))
    after, session = await service.start(state, "tom")
    tom = after.actors["tom"]
    assert tom.currency == 70 and tom.barter_stock_updated == later
    assert tom.trade_inventory["brass-hinge"] == 2 and len(tom.trade_inventory) == 8 - len(dropped)
    assert ("brass-hinge", 3) in [(o.thing.id, o.unit_price) for o in session.sells]


@pytest.mark.feature("FP-084")
async def test_prices_for_things_nobody_has_are_repaired() -> None:
    service, fake = barter(prices(buys={"ghost": 1}), prices())
    _, session = await service.start(_state(), "tom")
    assert "'ghost' is not the player's" in fake.requests[1].messages[-1].content
    assert session.buys


@pytest.mark.feature("FP-084")
@pytest.mark.parametrize("change", ["away", "hostile", "unwilling"])
async def test_only_present_willing_traders_trade(change: str) -> None:
    state = _state()
    tom = state.actors["tom"]
    if change == "away":
        tom.location_id = "kitchen"
    elif change == "hostile":
        tom.is_hostile = True
    else:
        tom.willing_to_trade = False
    with pytest.raises(RuleViolation):
        await barter()[0].start(state, "tom")


@pytest.mark.feature("FP-084")
async def test_a_merchant_sells_from_its_bag_but_not_what_it_wears() -> None:
    """B8-13: like legacy (`api.js:4795-4800`: `inventory` and `barterInventory` in the price
    prompt) the personal inventory is for sale too; worn gear is not, it could not be handed
    over."""
    state = _state()
    state.things["knife"] = Thing(id="knife", name="Knife", value=3)
    state.things["coat"] = Thing(id="coat", name="Coat", value=5, gear_slot="body")
    tom = state.actors["tom"]
    tom.inventory = {"knife": 1, "coat": 1}
    tom.gear = {"body": "coat"}
    service, fake = barter(prices(sells={"coat": 6}), prices(sells={"knife": 4}))
    _, session = await service.start(state, "tom")
    assert "'coat' is not theirs" in fake.requests[1].messages[-1].content
    assert [o.thing.id for o in session.sells] == ["knife"]
