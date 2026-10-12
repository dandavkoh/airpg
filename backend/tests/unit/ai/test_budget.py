import pytest

from app.ai.budget import Budget
from app.ai.fake import FakeGateway
from app.ai.gateway import AIBudgetExceeded, Message, StructuredRequest
from app.ai.schemas.intent import Intent

pytestmark = [pytest.mark.feature("TI-10"), pytest.mark.anyio]


def test_calls_per_turn_are_capped_and_reset_per_turn() -> None:
    budget = Budget(max_calls_per_turn=2, background_enabled=True)
    for _ in range(2):
        with budget.slot("narration", "t1"):
            pass
    with pytest.raises(AIBudgetExceeded) as info:
        with budget.slot("narration", "t1"):
            pass
    assert info.value.code == "budget_exceeded"
    with budget.slot("narration", "t2"):  # other turns are independent
        pass
    budget.end_turn("t1")
    with budget.slot("narration", "t1"):
        pass


@pytest.mark.feature("FP-112")
def test_background_lane_yields_to_foreground_and_can_be_disabled() -> None:
    budget = Budget(max_calls_per_turn=6, background_enabled=True)
    with budget.slot("narration", "t1"):
        with pytest.raises(AIBudgetExceeded) as info:
            with budget.slot("background", None):
                pass
    assert info.value.detail == "background: foreground call in flight"
    with budget.slot("background", None):  # free capacity again
        pass
    off = Budget(max_calls_per_turn=6, background_enabled=False)
    with pytest.raises(AIBudgetExceeded) as info:
        with off.slot("background", None):
            pass
    assert info.value.detail == "background: background prompts are disabled"


def test_a_failed_call_still_releases_the_foreground_slot() -> None:
    budget = Budget(max_calls_per_turn=6, background_enabled=True)
    with pytest.raises(RuntimeError):
        with budget.slot("narration", None):
            raise RuntimeError
    with budget.slot("background", None):
        pass


async def test_repair_retries_count_against_the_turn_budget() -> None:
    fake = FakeGateway({"intent": ["no json", "never asked"]}, budget=Budget(1, True))
    request = StructuredRequest(
        purpose="intent", messages=[Message("user", "x")], schema=Intent, turn_id="t1"
    )
    with pytest.raises(AIBudgetExceeded):
        await fake.complete_structured(request)
    assert len(fake.requests) == 1
