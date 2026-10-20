"""Structured output: tolerant extraction, strict validation, one repair retry (FP-115), and
language-neutral schemas (TI-15). Runs over FakeGateway; the LiteLLM path shares the code."""

import json
from datetime import datetime

import pytest
from pydantic import AwareDatetime, BaseModel

from app.ai.fake import FakeGateway
from app.ai.gateway import (
    AIEmptyResponse,
    AIInvalidOutput,
    Message,
    StructuredRequest,
    extract_json,
)
from app.ai.schemas.intent import Intent
from app.domain.world.time import GameTime

pytestmark = pytest.mark.anyio

VALID = {
    "reason": "The lock is old.",
    "type": "plausible",
    "check": {
        "reason": "Picking a lock needs nimble fingers.",
        "skill": "Lockpicking",
        "attribute": "Dexterity",
        "difficulty": "hard",
        "circumstance_modifiers": [{"amount": -2, "reason": "hairpin, not a lockpick"}],
    },
    "minutes": 5,
    "items_mentioned": ["hairpin"],
}


def intent_request(**kw: object) -> StructuredRequest[Intent]:
    return StructuredRequest(
        purpose="intent", messages=[Message("user", "I pick the lock.")], schema=Intent, **kw
    )


@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        'Sure! ```json\n{"a": 1}\n``` Hope that helps.',
        'Thinking {not json} ... {"a": 1} trailing }',
    ],
)
def test_extract_json_tolerates_prose_and_fences(text: str) -> None:
    assert json.loads(extract_json(text)) == {"a": 1}


def test_extract_json_without_object_raises() -> None:
    with pytest.raises(ValueError, match="no JSON object"):
        extract_json("I cannot do that.")


@pytest.mark.feature("FP-115")
async def test_valid_answer_is_parsed_and_the_schema_is_in_the_system_prompt() -> None:
    fake = FakeGateway({"intent": [f"Here you go:\n```json\n{json.dumps(VALID)}\n```"]})
    result = await fake.complete_structured(intent_request(system="base"))
    assert result.value.check is not None and result.value.check.difficulty == "hard"
    assert result.format_attempts == 1
    [req] = fake.requests
    assert req.system is not None and req.system.startswith("base\n\n")
    assert '"minutes"' in req.system  # the JSON schema
    fake.assert_consumed()


@pytest.mark.feature("FP-115")
async def test_invalid_answer_is_repaired_once_with_error_feedback() -> None:
    bad = json.dumps(VALID | {"minutes": "2 Stunden"})
    fake = FakeGateway({"intent": [bad, json.dumps(VALID)]})
    result = await fake.complete_structured(intent_request())
    assert result.format_attempts == 2
    first, retry = fake.requests
    assert len(first.messages) == 1  # recorded requests are snapshots
    assert retry.messages[-2] == Message("assistant", bad)
    feedback = retry.messages[-1].content
    assert retry.messages[-1].role == "user" and "minutes: " in feedback
    assert "2 Stunden" not in feedback  # errors name the field, never echo the input
    fake.assert_consumed()


@pytest.mark.feature("FP-115")
@pytest.mark.parametrize(
    ("answers", "error"),
    [
        (["no json here", "still none", "nope", "none"], AIInvalidOutput),
        ([json.dumps({"type": "plausible"}), *[json.dumps({"reason": "x"})] * 3], AIInvalidOutput),
        ([" ", "", " ", "", " "], AIEmptyResponse),  # one empty reply is free, then 1 + 3
    ],
    ids=["no-json", "schema-error", "empty"],
)
async def test_after_three_repairs_a_controlled_error_is_raised(  # legacy retryAttempts: 3
    answers: list[str], error: type[Exception]
) -> None:
    fake = FakeGateway({"intent": answers})
    with pytest.raises(error) as info:
        await fake.complete_structured(intent_request())
    assert len(fake.requests) == len(answers)  # one try plus exactly three repairs, no loop
    if isinstance(info.value, AIInvalidOutput):
        assert info.value.errors
    fake.assert_consumed()


@pytest.mark.feature("FP-115")
async def test_an_empty_reply_is_asked_again_without_using_up_the_repair() -> None:
    """B8 smoke: the free model sometimes answers nothing; that says nothing about the format,
    so the same request goes once more and the repair stays for a real format error."""
    bad = json.dumps(VALID | {"minutes": "2 Stunden"})
    fake = FakeGateway({"intent": ["", bad, json.dumps(VALID)]})
    result = await fake.complete_structured(intent_request())
    first, again, repair = fake.requests
    assert again.messages == first.messages  # the same request, no feedback about nothing
    assert repair.messages[-2] == Message("assistant", bad)
    assert result.format_attempts == 2
    fake.assert_consumed()


@pytest.mark.feature("FP-115")
async def test_repair_attempts_are_configurable() -> None:
    fake = FakeGateway({"intent": ["x"]})
    with pytest.raises(AIInvalidOutput):
        await fake.complete_structured(intent_request(repair_attempts=0))
    assert len(fake.requests) == 1


# --- TI-15: language-neutral structured data ------------------------------------------------


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize(
    "change",
    [
        {"minutes": "2 Stunden"},
        {"minutes": "120"},  # a number in a string
        {"minutes": "1.000"},
        {"minutes": 1.5},  # minutes are whole numbers
        {"minutes": "bis Mittag"},
        {"type": "plausibel"},  # enum keys stay English
        {"check": VALID["check"] | {"difficulty": "schwer"}},
        {"check": VALID["check"] | {"circumstance_modifiers": [{"amount": "+2", "reason": "r"}]}},
        {"check": VALID["check"] | {"circumstance_modifiers": [{"amount": "1.0", "reason": "r"}]}},
        {"check": VALID["check"] | {"circumstance_modifiers": [{"amount": 1.5, "reason": "r"}]}},
    ],
)
def test_intent_rejects_localized_values(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        Intent.model_validate_json(json.dumps(VALID | change), strict=True)


def test_intent_accepts_the_canonical_form_and_enforces_consistency() -> None:
    assert Intent.model_validate_json(json.dumps(VALID), strict=True).minutes == 5
    both = VALID["check"] | {"opposed": {"opponent": "Guard"}}
    with pytest.raises(ValueError, match="exactly one of difficulty or opposed"):
        Intent.model_validate_json(json.dumps(VALID | {"check": both}), strict=True)
    with pytest.raises(ValueError, match="only a plausible action"):
        Intent.model_validate_json(json.dumps(VALID | {"type": "trivial"}), strict=True)


class _Timed(BaseModel):
    """Game time and real timestamps as an AI schema must carry them (architecture §7.6)."""

    at: GameTime
    logged_at: AwareDatetime


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize(
    "answer",
    [
        {"at": "3. März, Mittag", "logged_at": "2026-10-12T10:00:00Z"},
        {"at": {"day_index": "3", "minute": 720}, "logged_at": "2026-10-12T10:00:00Z"},
        {"at": {"day_index": 3, "minute": 720}, "logged_at": "12. Oktober 2026, 10 Uhr"},
        {"at": {"day_index": 3, "minute": 720}, "logged_at": "2026-10-12T10:00:00"},  # no zone
    ],
)
async def test_date_text_is_rejected_through_the_repair_path(answer: dict[str, object]) -> None:
    fake = FakeGateway({"timed": [json.dumps(answer)] * 4})
    req = StructuredRequest(purpose="timed", messages=[Message("user", "x")], schema=_Timed)
    with pytest.raises(AIInvalidOutput):
        await fake.complete_structured(req)
    ok = {"at": {"day_index": 3, "minute": 720}, "logged_at": "2026-10-12T10:00:00Z"}
    value = (await FakeGateway({"timed": [json.dumps(ok)]}).complete_structured(req)).value
    assert value.at.total_minutes == 3 * 1440 + 720
    assert value.logged_at == datetime.fromisoformat("2026-10-12T10:00:00+00:00")
