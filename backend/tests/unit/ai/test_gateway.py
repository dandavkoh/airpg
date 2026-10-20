"""LiteLLMGateway against a mocked HTTP transport: the real LiteLLM code path runs, only the
socket is replaced. No test here reaches the network (see conftest `_block_network`)."""

import asyncio
import dataclasses
import json
import logging
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import litellm
import pytest
import tiktoken
from pydantic import BaseModel

from app.ai.budget import Budget
from app.ai.gateway import (
    AIBudgetExceeded,
    AIEmptyResponse,
    AIError,
    AIModelNotFound,
    AIRateLimited,
    AITimeout,
    AIUnavailable,
    LiteLLMGateway,
    Message,
    StructuredRequest,
    TextDelta,
    TextRequest,
    TextResult,
)
from app.ai.providers import ai_status, parse_providers
from app.ai.schemas.intent import Intent
from app.core.logging import configure_logging
from app.core.progress import ProgressHub

pytestmark = pytest.mark.anyio
CANARY = "selfhosted-canary-gw-4d2e8b1c"
BYTE_ENCODING = tiktoken.Encoding(
    name="bytes",
    pat_str=r"\S+|\s+",
    mergeable_ranks={bytes([i]): i for i in range(256)},
    special_tokens={},
)

Handler = Callable[[httpx.Request], Awaitable[httpx.Response]]


def completion(body: dict[str, Any], text: str = "hello") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "x",
            "object": "chat.completion",
            "created": 0,
            "model": body["model"],
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
        },
    )


def sse(text: str) -> bytes:
    chunk = {
        "id": "x",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": "m",
        "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}],
    }
    return f"data: {json.dumps(chunk)}\n\n".encode()


class Transport:
    """Records requests; `handler` decides the answer per request."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.handler: Handler = self.ok

    async def ok(self, request: httpx.Request) -> httpx.Response:
        return completion(json.loads(request.content))

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return await self.handler(request)

    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Transport]:
    t = Transport()
    monkeypatch.setattr(litellm.Router, "_time_to_sleep_before_retry", lambda *a, **k: 0)
    # Without LiteLLM's native tokenizer (Windows) token estimates download tiktoken data.
    monkeypatch.setattr(tiktoken, "get_encoding", lambda name: BYTE_ENCODING)
    monkeypatch.setattr(
        litellm, "aclient_session", httpx.AsyncClient(transport=httpx.MockTransport(t))
    )
    litellm.in_memory_llm_clients_cache.flush_cache()  # cached clients hold an older transport
    yield t
    litellm.in_memory_llm_clients_cache.flush_cache()


def gateway(
    providers: str,
    routes: dict[str, str | None] | None = None,
    *,
    stream: bool = False,
    **kw: Any,
) -> LiteLLMGateway:
    """`stream` for entries that do not set it (in AI_PROVIDERS it is required); whole answers
    by default here, so the transport stubs can send one JSON answer."""
    options = {"timeout": 5.0, "max_retries": 0} | kw
    entries = [{"stream": stream} | e for e in json.loads(providers)]
    return LiteLLMGateway(parse_providers(json.dumps(entries)), routes or {}, **options)


ONE = '[{"name":"a","model":"openai/model-a","api_base":"http://a.test/v1"}]'
TWO = (
    '[{"name":"a","model":"openai/model-a","api_base":"http://a.test/v1"},'
    '{"name":"b","model":"openai/model-b","api_base":"http://b.test/v1"}]'
)
REQ = TextRequest(purpose="narration", messages=[Message("user", "hi")], system="sys")


@pytest.mark.feature("FP-110")
async def test_completion_returns_text_usage_and_provider(transport: Transport) -> None:
    result = await gateway(ONE).complete_text(REQ)
    assert result.text == "hello"
    assert (result.provider, result.model, result.attempts) == ("a", "openai/model-a", 1)
    assert result.usage is not None and result.usage.prompt_tokens == 3
    [body] = transport.bodies()
    assert body["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hi"},
    ]
    assert str(transport.requests[0].url) == "http://a.test/v1/chat/completions"


@pytest.mark.feature("FP-110")
async def test_keyless_self_hosted_provider_never_uses_environment_keys(
    transport: Transport, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", CANARY)
    await gateway(ONE).complete_text(REQ)
    assert transport.requests[0].headers["authorization"] == "Bearer none"


@pytest.mark.feature("FP-111")
async def test_timeout_is_retried_then_raises_ai_timeout(transport: Transport) -> None:
    async def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    transport.handler = slow
    with pytest.raises(AITimeout):
        await gateway(ONE, max_retries=1).complete_text(REQ)
    assert len(transport.requests) == 2


@pytest.mark.feature("FP-111")
async def test_rate_limit_carries_retry_after(transport: Transport) -> None:
    async def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, headers={"retry-after": "7"}, json={"error": {"message": "slow"}}
        )

    transport.handler = limited
    with pytest.raises(AIRateLimited) as info:
        await gateway(ONE).complete_text(REQ)
    assert info.value.retry_after == 7.0
    assert info.value.code == "ai_rate_limited" and info.value.status == 429


@pytest.mark.feature("FP-111")
async def test_server_error_is_retried_a_bounded_number_of_times(transport: Transport) -> None:
    async def down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "down"}})

    transport.handler = down
    with pytest.raises(AIUnavailable):
        await gateway(ONE, max_retries=2).complete_text(REQ)
    assert len(transport.requests) == 3


@pytest.mark.feature("FP-111")
async def test_connection_error_raises_ai_unavailable(transport: Transport) -> None:
    async def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    transport.handler = refused
    with pytest.raises(AIUnavailable):
        await gateway(ONE).complete_text(REQ)


@pytest.mark.feature("FP-111")
async def test_unknown_model_raises_model_not_found(transport: Transport) -> None:
    async def missing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model not found"}})

    transport.handler = missing
    with pytest.raises(AIModelNotFound):
        await gateway(ONE).complete_text(REQ)


@pytest.mark.feature("FP-111")
async def test_empty_answer_raises_empty_response(transport: Transport) -> None:
    async def empty(request: httpx.Request) -> httpx.Response:
        return completion(json.loads(request.content), text="  ")

    transport.handler = empty
    with pytest.raises(AIEmptyResponse):
        await gateway(ONE).complete_text(REQ)
    assert len(transport.requests) == 1  # not a transport error: no transport retry


@pytest.mark.feature("FP-111")
async def test_fallback_to_second_provider(transport: Transport) -> None:
    async def a_down(request: httpx.Request) -> httpx.Response:
        if request.url.host == "a.test":
            return httpx.Response(500, json={"error": {"message": "boom"}})
        return completion(json.loads(request.content), text="from b")

    transport.handler = a_down
    result = await gateway(TWO, max_retries=1).complete_text(REQ)
    assert (result.text, result.provider) == ("from b", "b")
    assert [r.url.host for r in transport.requests] == ["a.test", "a.test", "b.test"]
    assert result.attempts == 3


@pytest.mark.feature("FP-113")
async def test_route_picks_the_first_provider_and_null_disables_a_purpose(
    transport: Transport,
) -> None:
    gw = gateway(TWO, {"narration": "b", "image": None})
    assert (await gw.complete_text(REQ)).provider == "b"
    with pytest.raises(AIUnavailable):
        await gw.complete_text(TextRequest(purpose="image", messages=[Message("user", "x")]))
    assert len(transport.requests) == 1


@pytest.mark.feature("FP-112")
async def test_provider_concurrency_limit_queues_calls(transport: Transport) -> None:
    active, peak = 0, 0

    async def slow(request: httpx.Request) -> httpx.Response:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.02)
        active -= 1
        return completion(json.loads(request.content))

    transport.handler = slow
    providers = (
        '[{"name":"a","model":"openai/m","api_base":"http://a.test/v1","max_concurrency":2}]'
    )
    gw = gateway(providers)
    results = await asyncio.gather(*[gw.complete_text(REQ) for _ in range(5)])
    assert len(results) == 5 and peak == 2


@pytest.mark.feature("FP-119")
async def test_prefill_and_system_prompt_append(transport: Transport) -> None:
    async def answer(request: httpx.Request) -> httpx.Response:
        return completion(json.loads(request.content), text=' "x": 1}')

    transport.handler = answer
    providers = (
        '[{"name":"a","model":"openai/m","api_base":"http://a.test/v1",'
        '"system_prompt_append":"Be brief.","prefill":"{","extra":{"temperature":0.2}}]'
    )
    result = await gateway(providers).complete_text(REQ)
    assert result.text == '{ "x": 1}'
    [body] = transport.bodies()
    assert body["messages"][0] == {"role": "system", "content": "sys\n\nBe brief."}
    assert body["messages"][-1] == {"role": "assistant", "content": "{"}
    assert body["temperature"] == 0.2


@pytest.mark.feature("FP-119")
async def test_options_a_model_does_not_take_are_logged_once(
    transport: Transport, caplog: pytest.LogCaptureFixture
) -> None:
    gw = gateway(
        '[{"name":"a","model":"openai/m","api_base":"http://a.test/v1",'
        '"extra":{"temperature":0.2,"top_k":40}}]'
    )
    for _ in range(2):
        await gw.complete_text(REQ)
    [record] = [r for r in caplog.records if r.getMessage() == "ai_params_unsupported"]
    assert record.__dict__["params"] == ["top_k"]


async def collect(stream: AsyncIterator[TextDelta | TextResult]) -> list[TextDelta | TextResult]:
    return [item async for item in stream]


def streaming(*parts: bytes, then: Exception | None = None, delay: float = 0) -> Handler:
    async def handler(request: httpx.Request) -> httpx.Response:
        async def body() -> AsyncIterator[bytes]:
            for part in parts:
                await asyncio.sleep(delay)
                yield part
            if then:
                raise then

        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body())

    return handler


@pytest.mark.feature("FP-114")
async def test_stream_yields_deltas_then_the_full_result(transport: Transport) -> None:
    transport.handler = streaming(sse("Hel"), sse("lo"), b"data: [DONE]\n\n")
    *deltas, result = await collect(gateway(ONE, stream=True).stream_text(REQ))
    assert deltas == [TextDelta("Hel"), TextDelta("lo")]
    assert isinstance(result, TextResult) and result.text == "Hello"


@pytest.mark.feature("FP-114")
async def test_stream_abort_raises_ai_unavailable(transport: Transport) -> None:
    transport.handler = streaming(sse("Hel"), then=httpx.RemoteProtocolError("peer closed"))
    seen: list[TextDelta | TextResult] = []
    with pytest.raises(AIUnavailable):
        async for item in gateway(ONE, stream=True).stream_text(REQ):
            seen.append(item)
    assert seen == [TextDelta("Hel")]  # no final result: the caller must not commit


@pytest.mark.feature("FP-114")
async def test_stalled_stream_raises_ai_timeout(transport: Transport) -> None:
    transport.handler = streaming(sse("Hel"), sse("lo"), delay=0.3)
    with pytest.raises(AITimeout):
        await collect(gateway(ONE, stream=True, timeout=0.1).stream_text(REQ))


@pytest.mark.feature("FP-114")
async def test_stream_falls_back_when_the_first_provider_cannot_open(transport: Transport) -> None:
    ok = streaming(sse("b"), b"data: [DONE]\n\n")

    async def a_down(request: httpx.Request) -> httpx.Response:
        if request.url.host == "a.test":
            return httpx.Response(503, json={"error": {"message": "down"}})
        return await ok(request)

    transport.handler = a_down
    *_, result = await collect(gateway(TWO, stream=True).stream_text(REQ))
    assert isinstance(result, TextResult) and result.provider == "b"


@pytest.mark.feature("TI-05")
async def test_canary_key_is_not_in_errors_or_logs(
    transport: Transport, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging()

    async def echo_key(request: httpx.Request) -> httpx.Response:
        auth = request.headers["authorization"]
        return httpx.Response(401, json={"error": {"message": f"invalid key {auth}"}})

    transport.handler = echo_key
    providers = (
        f'[{{"name":"a","model":"openai/m","api_base":"http://a.test/v1","api_key":"{CANARY}"}}]'
    )
    with pytest.raises(AIUnavailable) as info:
        await gateway(providers).complete_text(REQ)
    logging.getLogger("test").info("after")
    out = capsys.readouterr()
    assert transport.requests[0].headers["authorization"] == f"Bearer {CANARY}"
    for text in (str(info.value), repr(info.value), str(info.value.detail), out.out, out.err):
        assert CANARY not in text
    assert info.value.__cause__ is None and info.value.__context__ is None
    assert "ai_provider_failed" in out.out


async def test_the_suite_notices_network_access_even_when_it_is_swallowed(
    _block_network: list[object],
) -> None:
    gw = gateway('[{"name":"a","model":"openai/m","api_base":"http://example.invalid/v1"}]')
    with pytest.raises(AIUnavailable):
        await gw.complete_text(REQ)  # no mocked transport: LiteLLM tries the real network
    assert _block_network, "the blocked attempt must be recorded"
    _block_network.clear()  # expected here; any other test fails at teardown


INTENT = '{"reason":"r","type":"trivial","minutes":1}'


@pytest.mark.feature("FP-115")
@pytest.mark.parametrize("supported", [True, False])
async def test_response_format_only_when_litellm_confirms_support(
    transport: Transport, monkeypatch: pytest.MonkeyPatch, supported: bool
) -> None:
    async def answer(request: httpx.Request) -> httpx.Response:
        return completion(json.loads(request.content), text=INTENT)

    transport.handler = answer
    checked: list[str] = []

    def supports(model: str) -> bool:
        checked.append(model)
        return supported

    monkeypatch.setattr(litellm, "supports_response_schema", supports)
    gw = gateway(ONE)
    req = StructuredRequest(purpose="intent", messages=[Message("user", "x")], schema=Intent)
    for _ in range(2):
        assert (await gw.complete_structured(req)).value.minutes == 1
    assert checked == ["openai/model-a"]  # checked once per provider
    body = transport.bodies()[0]
    assert ("response_format" in body) is supported
    assert '"minutes"' in body["messages"][0]["content"]  # schema is always in the prompt


@pytest.mark.feature("TI-09")
async def test_each_call_logs_metadata_but_no_prompt_text(
    transport: Transport, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging()
    await gateway(ONE).complete_text(replace_turn(REQ, "turn-7"))
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    [call] = [line for line in lines if line["event"] == "ai_call"]
    expected = {
        "purpose": "narration",
        "turn_id": "turn-7",
        "outcome": "ok",
        "provider": "a",
        "model": "openai/model-a",
        "prompt_tokens": 3,
        "completion_tokens": 1,
        "attempts": 1,
    }
    assert {key: call[key] for key in expected} == expected
    assert isinstance(call["latency_ms"], int) and "cost" in call
    assert "hi" not in json.dumps(call) and "hello" not in json.dumps(call)


@pytest.mark.feature("TI-09")
def test_json_lines_carry_no_litellm_redaction_marker(capsys: pytest.CaptureFixture[str]) -> None:
    # importing LiteLLM (gateway) filters e.g. uvicorn.error and stamps each record it saw
    configure_logging()
    logging.getLogger("uvicorn.error").info("server started")
    [line] = [json.loads(x) for x in capsys.readouterr().out.splitlines() if "server started" in x]
    assert "litellm_redacted" not in line


def replace_turn(req: TextRequest, turn_id: str) -> TextRequest:
    return dataclasses.replace(req, turn_id=turn_id)


@pytest.mark.feature("FP-116")
async def test_full_prompts_go_to_the_debug_dir_only_when_enabled(
    transport: Transport, tmp_path: Path
) -> None:
    await gateway(ONE).complete_text(REQ)
    assert not any(tmp_path.iterdir())
    debug = tmp_path / "debug"
    await gateway(ONE, debug_dir=debug).complete_text(REQ)
    [file] = debug.iterdir()
    [record] = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    assert record["messages"][-1] == {"role": "user", "content": "hi"}
    assert record["reply"] == "hello" and record["purpose"] == "narration"


@pytest.mark.feature("TI-10")
async def test_gateway_enforces_the_budget_before_calling(transport: Transport) -> None:
    gw = gateway(ONE, budget=Budget(max_calls_per_turn=1, background_enabled=False))
    with pytest.raises(AIBudgetExceeded):
        await gw.complete_text(TextRequest(purpose="background", messages=REQ.messages))
    await gw.complete_text(replace_turn(REQ, "t"))
    with pytest.raises(AIBudgetExceeded):
        await gw.complete_text(replace_turn(REQ, "t"))
    with pytest.raises(AIBudgetExceeded):
        await collect(gw.stream_text(replace_turn(REQ, "t")))
    assert len(transport.requests) == 1


@pytest.mark.feature("TI-09")
async def test_stream_requests_and_reports_usage(transport: Transport) -> None:
    usage = {
        "id": "x",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": "m",
        "choices": [],
        "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9},
    }
    transport.handler = streaming(
        sse("Hel"), sse("lo"), f"data: {json.dumps(usage)}\n\n".encode(), b"data: [DONE]\n\n"
    )
    *_, result = await collect(gateway(ONE, stream=True).stream_text(REQ))
    assert transport.bodies()[0]["stream_options"] == {"include_usage": True}
    assert isinstance(result, TextResult) and result.text == "Hello"
    assert result.usage is not None and result.usage.prompt_tokens == 7


@pytest.mark.feature("TI-14")
async def test_a_streaming_answer_reports_progress_every_thousand_characters(
    transport: Transport,
) -> None:
    """A slow model stays visibly alive: inside a tracked request the stream reports what
    arrived (`app/core/progress.py`); outside it nothing happens."""
    transport.handler = streaming(*(sse("x" * 400) for _ in range(6)), b"data: [DONE]\n\n")
    hub = ProgressHub()
    with hub.track("gen-1"):
        await collect(gateway(ONE, stream=True).stream_text(REQ))
    events = hub.channels["gen-1"].events
    assert [(e.step, e.chars) for e in events] == [
        ("receiving", 1200),
        ("receiving", 2000),
        ("done", 0),
    ]


STREAMED = '[{"name":"a","model":"openai/model-a","api_base":"http://a.test/v1","stream":true}]'


@pytest.mark.feature("TI-09")
async def test_each_provider_decides_whether_its_calls_stream(transport: Transport) -> None:
    """`stream` in every AI_PROVIDERS entry, required (user decision 2026-10-15): true, the
    call streams, the timeout measures silence and slow models keep their connection; false,
    the answer comes whole, the live narration as one delta. In a fallback each provider keeps
    its own way."""
    assert ai_status('[{"name":"a","model":"m"}]') == ("misconfigured", ["AI_PROVIDERS.0.stream"])
    transport.handler = streaming(sse("Hel"), sse("lo"), b"data: [DONE]\n\n")
    assert (await gateway(STREAMED).complete_text(REQ)).text == "Hello"
    assert transport.bodies()[-1]["stream"] is True
    transport.handler = transport.ok  # one whole JSON answer
    whole = await collect(gateway(ONE).stream_text(REQ))
    assert "stream" not in transport.bodies()[-1]
    assert [type(i) for i in whole] == [TextDelta, TextResult]
    assert isinstance(whole[0], TextDelta) and whole[0].text == whole[1].text  # type: ignore[union-attr]

    mixed = (
        '[{"name":"a","model":"openai/model-a","api_base":"http://a.test/v1","stream":true},'
        '{"name":"b","model":"openai/model-b","api_base":"http://b.test/v1","stream":false}]'
    )

    async def a_down_b_whole(request: httpx.Request) -> httpx.Response:
        if request.url.host == "a.test":
            return httpx.Response(503, json={"error": {"message": "down"}})
        return await transport.ok(request)

    transport.handler = a_down_b_whole
    result = await gateway(mixed).complete_text(REQ)
    assert result.provider == "b"
    assert [b.get("stream") for b in transport.bodies()[-2:]] == [True, None]


async def test_max_tokens_default_applies_unless_the_request_sets_one(transport: Transport) -> None:
    gw = gateway(ONE, default_max_tokens=4000)
    await gw.complete_text(REQ)
    await gw.complete_text(dataclasses.replace(REQ, max_tokens=50))
    assert [b["max_tokens"] for b in transport.bodies()] == [4000, 50]


@pytest.mark.feature("TI-05")
def test_importing_the_gateway_does_not_load_a_dotenv_file(tmp_path: Path) -> None:
    """LiteLLM would `load_dotenv()` from the working directory upwards on import."""
    (tmp_path / ".env").write_text("CANARY_FROM_DOTENV=leaked\n")
    backend = Path(__file__).resolve().parents[3]
    code = "import os, app.ai.gateway; print(os.environ.get('CANARY_FROM_DOTENV'))"
    env = {k: v for k, v in os.environ.items() if k != "CANARY_FROM_DOTENV"}
    env["PYTHONPATH"] = str(backend)
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip() == "None"


NIM = (
    '[{"name":"n","model":"nvidia_nim/z-ai/glm","api_base":"http://n.test/v1",'
    '"api_key":"k-test-0000"}]'
)


@pytest.mark.feature("FP-111")
@pytest.mark.parametrize("providers", [ONE, NIM], ids=["openai", "nvidia_nim"])
@pytest.mark.parametrize("failure", ["dropped", "500"])
async def test_only_the_router_retries(transport: Transport, providers: str, failure: str) -> None:
    """S14 smoke: with nvidia_nim the inner OpenAI client retried every attempt twice more."""

    async def bad(request: httpx.Request) -> httpx.Response:
        if failure == "dropped":
            raise httpx.RemoteProtocolError("peer closed")
        return httpx.Response(500, json={"error": {"message": "x"}})

    transport.handler = bad
    with pytest.raises(AIError):
        await gateway(providers, max_retries=2).complete_text(REQ)
    assert len(transport.requests) == 3
    body = transport.bodies()[0]
    assert "max_retries" not in body and "allowed_openai_params" not in body


async def test_a_streamed_structured_call_is_validated_as_a_whole(transport: Transport) -> None:
    class Answer(BaseModel):
        word: str

    transport.handler = streaming(sse('{"wo'), sse('rd": "pong"}'), b"data: [DONE]\n\n")
    req = StructuredRequest(purpose="generation", messages=[Message("user", "hi")], schema=Answer)
    result = await gateway(STREAMED).complete_structured(req)
    assert result.value == Answer(word="pong")
    assert transport.bodies()[0]["stream"] is True
