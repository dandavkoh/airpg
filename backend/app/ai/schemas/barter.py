"""Output of the barter pricing prompt (FP-084; legacy `prompts/_includes/barter-prices.njk`,
XML → JSON). Prices are whole currency units per item; things are named by id."""

from pydantic import BaseModel, ConfigDict, Field

from app.ai.schemas.crafting import CraftedThing
from app.domain.fields import LongText, Text
from app.domain.ids import Id


class _Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Price(_Plan):
    thing_id: Id
    unit_price: int = Field(ge=0)


class NewStock(CraftedThing):
    unit_price: int = Field(ge=0, description="What the merchant asks per unit.")


class BarterPrices(_Plan):
    reasoning: Text = Field("", description="The merchant's general approach, briefly.")
    continue_trading: bool = Field(True, description="false: refuses to trade for now.")
    merchant_currency: int | None = Field(
        None, ge=0, description="Only when the stock is refreshed: the merchant's currency now."
    )
    haggle_response: LongText = Field("", description="Only when haggling: what they say.")
    buys: list[Price] = Field(default=[], max_length=60, description="Player items they buy.")
    sells: list[Price] = Field(default=[], max_length=60, description="Their items for sale.")
    new_stock: list[NewStock] = Field(default=[], max_length=16)
