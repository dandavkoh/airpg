"""Barter use cases (FP-084, BUG-12). Source: `api.js` `/api/npcs/:id/trade/{session,haggle,
commit,conclude}`, `runBarterPricingPrompt`.

One AI call prices a session (and refreshes the stock once a game day); each haggle rolls the
opposed check and reprices with one call. Committing is pure rules: validated against the
session, settled atomically, currency never below zero.
"""

from collections.abc import Callable, Sequence
from datetime import datetime

from pydantic import BaseModel, Field

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIGateway, Message, StructuredRequest
from app.ai.proposals import apply_all, history_command
from app.ai.schemas.barter import BarterPrices
from app.application.crafting_service import created_thing
from app.domain.characters.actor import Actor
from app.domain.characters.gear import equipped_items
from app.domain.combat import can_act, is_hostile
from app.domain.commands import (
    AddThing,
    ChangeCurrency,
    Command,
    EndBarterSession,
    Holder,
    MoveThing,
    RemoveThing,
    SetBarterSession,
    SetTradeState,
)
from app.domain.errors import RuleViolation
from app.domain.ids import Id, new_id
from app.domain.items.barter import (
    BarterSession,
    HaggleCheck,
    HaggleLine,
    Line,
    Settlement,
    haggle_check,
    haggle_skill,
    settle,
    stock_to_drop,
)
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.history import Role
from app.domain.world.time import GameTime

BARTER = "barter"  # AI purpose


class Offer(BaseModel):
    thing: Thing
    count: int
    unit_price: int


class SessionView(BaseModel):
    session_id: Id
    npc_id: Id
    expires: GameTime
    buys: list[Offer] = Field(description="Player items the merchant buys, at these prices.")
    sells: list[Offer] = Field(description="Merchant items for sale, at these prices.")
    player_currency: int
    merchant_currency: int
    check: HaggleCheck | None = None
    response: str = ""
    refused: bool = False


class TradeResult(BaseModel):
    settlement: Settlement
    received_by_player: list[Id]
    received_by_merchant: list[Id]


def _value(thing: Thing) -> int:
    """Legacy `resolveThingStandardValueDetails`: the stated value, else 0."""
    return int(thing.value or 0)


def _held(actor: Actor) -> dict[str, int]:
    """What a merchant can sell: stock and bag, as in legacy (B8-13); worn gear stays on."""
    worn = equipped_items(actor)
    return {k: n for k, n in {**actor.inventory, **actor.trade_inventory}.items() if k not in worn}


def view(state: GameState, session: BarterSession, **extra: object) -> SessionView:
    player, npc = state.actors[state.player_id], state.actors[session.npc_id]
    mine, theirs = player.inventory, _held(npc)
    return SessionView(
        session_id=session.id,
        npc_id=npc.id,
        expires=session.expires,
        buys=[
            Offer(thing=state.things[i], count=mine[i], unit_price=p)
            for i, p in session.buys.items()
            if i in mine
        ],
        sells=[
            Offer(thing=state.things[i], count=theirs[i], unit_price=p)
            for i, p in session.sells.items()
            if i in theirs
        ],
        player_currency=player.currency,
        merchant_currency=npc.currency,
        **extra,
    )


class Barter:
    def __init__(
        self, gateway: Callable[[], AIGateway], rules: CampaignRules, now: Callable[[], datetime]
    ):
        self.gateway, self.rules, self.now = gateway, rules, now

    def _apply(self, state: GameState, commands: Sequence[Command]) -> GameState:
        return apply_all(state, commands, self.rules)

    def _merchant(self, state: GameState, npc_id: str) -> Actor:
        npc = state.actors.get(npc_id)
        player = state.actors[state.player_id]
        if npc is None or not npc.is_npc or npc.location_id != player.location_id:
            raise RuleViolation("not_present", f"{npc_id!r} is not here")
        if not can_act(npc) or is_hostile(state, npc):
            raise RuleViolation("unwilling", f"{npc.name!r} does not trade now")
        refused = npc.trade_refused_until
        if not npc.willing_to_trade or (
            refused and state.time.total_minutes < refused.total_minutes
        ):
            raise RuleViolation("unwilling", f"{npc.name!r} is not willing to trade right now")
        return npc

    def _session(self, state: GameState, session_id: str) -> BarterSession:
        session = state.barter_sessions.get(session_id)
        if session is None:
            raise RuleViolation("unknown_reference", f"no barter session {session_id!r}")
        if state.time.total_minutes > session.expires.total_minutes:
            raise RuleViolation("session_expired", "the barter session has expired")
        return session

    async def _prices(
        self, state: GameState, npc: Actor, refreshing: bool, haggle: dict[str, object] | None
    ) -> BarterPrices:
        player = state.actors[state.player_id]
        mine, theirs = player.inventory, _held(npc)

        def check(prices: BarterPrices) -> list[str]:
            problems = [
                f"buys: {p.thing_id!r} is not the player's"
                for p in prices.buys
                if p.thing_id not in mine
            ]
            problems += [
                f"sells: {p.thing_id!r} is not theirs"
                for p in prices.sells
                if p.thing_id not in theirs
            ]
            if not refreshing and (prices.new_stock or prices.merchant_currency is not None):
                problems.append("no new stock and no merchant_currency without a refresh")
            if refreshing and prices.merchant_currency is None:
                problems.append("give merchant_currency after the refresh")
            if len(prices.new_stock) > self.rules.barter.max_new_stock:
                problems.append(f"at most {self.rules.barter.max_new_stock} new stock items")
            return problems

        req = StructuredRequest(
            purpose=BARTER,
            system=system_prompt(state.world, state.language),
            messages=[
                Message(
                    "user",
                    user_prompt(
                        "barter_prices",
                        state,
                        npc=npc,
                        player=player,
                        refreshing=refreshing,
                        max_new_stock=self.rules.barter.max_new_stock,
                        haggle=haggle,
                        player_items=[
                            (state.things[i], n, _value(state.things[i])) for i, n in mine.items()
                        ],
                        merchant_items=[
                            (state.things[i], n, _value(state.things[i])) for i, n in theirs.items()
                        ],
                    ),
                )
            ],
            schema=BarterPrices,
            check=check,
        )
        return (await self.gateway().complete_structured(req)).value

    def _refuse(self, state: GameState, npc: Actor) -> GameState:
        until = state.time.plus(self.rules.barter.refusal_minutes)
        return self._apply(
            state,
            [
                SetTradeState(
                    actor_id=npc.id, refused_until=until, stock_updated=npc.barter_stock_updated
                )
            ],
        )

    async def start(self, state: GameState, npc_id: str) -> tuple[GameState, SessionView]:
        npc = self._merchant(state, npc_id)
        state = state.model_copy(deep=True)  # the stock refresh uses the campaign RNG
        drop = stock_to_drop(npc, state.time, self.rules.barter, state.rng)
        refreshing = drop is not None
        if drop:
            state = self._apply(
                state,
                [
                    RemoveThing(
                        thing_id=i,
                        count=npc.trade_inventory[i],
                        holder=Holder(kind="trade", id=npc.id),
                    )
                    for i in drop
                ],
            )
            npc = state.actors[npc_id]
        prices = await self._prices(state, npc, refreshing, None)
        if not prices.continue_trading:
            return self._refuse(state, npc), view(
                state, BarterSession(id="refused", npc_id=npc.id, expires=state.time), refused=True
            )
        commands: list[Command] = []
        sells = {p.thing_id: p.unit_price for p in prices.sells}
        if refreshing:
            taken = set(state.things)
            for plan in prices.new_stock:
                thing_id = new_id(plan.name, taken, "thing")
                taken.add(thing_id)
                thing = created_thing(plan, thing_id, npc.level, plan.kind, state.rng)
                commands.append(
                    AddThing(thing=thing, count=plan.count, holder=Holder(kind="trade", id=npc.id))
                )
                sells[thing_id] = plan.unit_price
            if prices.merchant_currency is not None:
                commands.append(
                    ChangeCurrency(actor_id=npc.id, delta=prices.merchant_currency - npc.currency)
                )
            commands.append(
                SetTradeState(
                    actor_id=npc.id, refused_until=npc.trade_refused_until, stock_updated=state.time
                )
            )
        session = BarterSession(
            id=new_id(f"barter-{npc.id}", state.barter_sessions, "barter"),
            npc_id=npc.id,
            expires=state.time.plus(self.rules.barter.session_minutes),
            buys={p.thing_id: p.unit_price for p in prices.buys},
            sells=sells,
        )
        state = self._apply(state, [*commands, SetBarterSession(session=session)])
        return state, view(state, session)

    async def haggle(
        self, state: GameState, session_id: str, offer: str
    ) -> tuple[GameState, SessionView]:
        session = self._session(state, session_id)
        npc = self._merchant(state, session.npc_id)
        player = state.actors[state.player_id]
        state = state.model_copy(deep=True)
        labels = {k: s.label for k, s in state.skills.items()}
        rolled = haggle_check(haggle_skill(player, labels), haggle_skill(npc, labels), state.rng)
        history = [*session.haggle_history, HaggleLine(speaker=player.name, text=offer)]
        prices = await self._prices(
            state, npc, False, {"offer": offer, "check": rolled, "history": history}
        )
        response = prices.haggle_response.strip()
        lines = [
            history_command(
                state, role=Role.USER, kind="barter-haggle", content=offer, created_at=self.now()
            ),
        ]
        state = self._apply(state, lines)
        if response:
            entry = history_command(
                state,
                role=Role.ASSISTANT,
                kind="barter-haggle",
                content=response,
                created_at=self.now(),
            )
            state = self._apply(state, [entry])
        if not prices.continue_trading:
            state = self._apply(self._refuse(state, npc), [EndBarterSession(session_id=session.id)])
            return state, view(state, session, check=rolled, response=response, refused=True)
        updated = session.model_copy(
            update={
                "buys": {p.thing_id: p.unit_price for p in prices.buys},
                "sells": {p.thing_id: p.unit_price for p in prices.sells},
                "haggle_history": [*history, HaggleLine(speaker=npc.name, text=response)][-20:],
                "expires": state.time.plus(self.rules.barter.session_minutes),
            }
        )
        state = self._apply(state, [SetBarterSession(session=updated)])
        return state, view(state, updated, check=rolled, response=response)

    def commit(
        self,
        state: GameState,
        session_id: str,
        gives: list[Line],
        takes: list[Line],
        *,
        accept_shortfall: bool,
    ) -> tuple[GameState, TradeResult]:
        session = self._session(state, session_id)
        npc = self._merchant(state, session.npc_id)
        player = state.actors[state.player_id]
        settlement = settle(session, player, npc, gives, takes, accept_shortfall=accept_shortfall)
        commands: list[Command] = []
        taken = set(state.things)
        to_player: list[str] = []
        to_merchant: list[str] = []

        def move(
            thing_id: str, count: int, source: Holder, target: Holder, received: list[str]
        ) -> None:
            available = (
                state.actors[source.id].inventory
                if source.kind == "actor"
                else state.actors[source.id].trade_inventory
            )
            split = None
            if count < available[thing_id]:
                split = new_id(state.things[thing_id].name, taken, "thing")
                taken.add(split)
            commands.append(
                MoveThing(
                    thing_id=thing_id, count=count, source=source, target=target, new_id=split
                )
            )
            received.append(split or thing_id)

        for line in gives:
            move(
                line.thing_id,
                line.count,
                Holder(kind="actor", id=player.id),
                Holder(kind="trade", id=npc.id),
                to_merchant,
            )
        for line in takes:
            kind = "actor" if line.thing_id in npc.inventory else "trade"
            move(
                line.thing_id,
                line.count,
                Holder(kind=kind, id=npc.id),
                Holder(kind="actor", id=player.id),
                to_player,
            )
        money = settlement.player_pays - settlement.merchant_pays
        if money:
            commands += [
                ChangeCurrency(actor_id=player.id, delta=-money),
                ChangeCurrency(actor_id=npc.id, delta=money),
            ]
        commands.append(EndBarterSession(session_id=session.id))
        state = self._apply(state, commands)
        entry = history_command(
            state, role=Role.SYSTEM, kind="trade", content="", created_at=self.now()
        )
        state = self._apply(state, [entry])
        return state, TradeResult(
            settlement=settlement, received_by_player=to_player, received_by_merchant=to_merchant
        )

    def conclude(self, state: GameState, session_id: str) -> GameState:
        if session_id not in state.barter_sessions:
            raise RuleViolation("unknown_reference", f"no barter session {session_id!r}")
        return self._apply(state, [EndBarterSession(session_id=session_id)])
