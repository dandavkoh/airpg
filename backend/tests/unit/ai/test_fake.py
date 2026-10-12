import json
from pathlib import Path

import pytest

from app.ai.fake import FakeGateway
from app.ai.gateway import AIEmptyResponse, AITimeout, Message, TextDelta, TextRequest, TextResult

pytestmark = [pytest.mark.feature("FP-117"), pytest.mark.anyio]


def req(purpose: str) -> TextRequest:
    return TextRequest(purpose=purpose, messages=[Message("user", "x")])


async def test_answers_and_errors_are_played_in_order_per_purpose() -> None:
    fake = FakeGateway({"intent": [AITimeout("fake"), "first"], "narration": ["Once upon a time."]})
    with pytest.raises(AITimeout):
        await fake.complete_text(req("intent"))
    assert (await fake.complete_text(req("intent"))).text == "first"
    items = [item async for item in fake.stream_text(req("narration"))]
    assert "".join(i.text for i in items if isinstance(i, TextDelta)) == "Once upon a time."
    assert isinstance(items[-1], TextResult) and items[-1].text == "Once upon a time."
    fake.assert_consumed()
    assert [r.purpose for r in fake.requests] == ["intent", "intent", "narration"]


async def test_unexpected_calls_and_leftovers_fail_loudly() -> None:
    fake = FakeGateway({"intent": ["a", "b"], "narration": [" "]})
    with pytest.raises(AssertionError, match="no scripted answer left for 'other'"):
        await fake.complete_text(req("other"))
    with pytest.raises(AIEmptyResponse):
        await fake.complete_text(req("narration"))
    await fake.complete_text(req("intent"))
    with pytest.raises(AssertionError, match="unused scripted answers {'intent': 1}"):
        fake.assert_consumed()


async def test_script_file(tmp_path: Path) -> None:
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"intent": [{"error": "AITimeout"}, {"text": "ok"}]}))
    fake = FakeGateway.from_file(script)
    with pytest.raises(AITimeout):
        await fake.complete_text(req("intent"))
    assert (await fake.complete_text(req("intent"))).text == "ok"
    fake.assert_consumed()
