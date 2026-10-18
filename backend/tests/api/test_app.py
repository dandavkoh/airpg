import json
import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app import VERSION
from app.ai.fake import FakeGateway

CANARY = "sk-or-v1-canary-0123456789abcdef"
PLAIN_CANARY = "selfhosted-canary-7f3a9c"  # no sk- prefix: only registration masks it

pytestmark = [pytest.mark.feature("TI-06"), pytest.mark.anyio]


def client(app: FastAPI) -> AsyncClient:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    return AsyncClient(transport=transport, base_url="http://test")


def assert_problem(body: dict[str, object], status: int, code: str) -> None:
    assert body["type"] == "about:blank"
    assert body["status"] == status
    assert body["code"] == code
    assert isinstance(body["title"], str) and body["title"]
    assert isinstance(body["request_id"], str) and body["request_id"]


async def test_health_without_ai_config(make_app: Callable[..., FastAPI]) -> None:
    response = await client(make_app()).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": VERSION,
        "data_dir_writable": True,
        "ai": "unconfigured",
    }
    assert response.headers["x-request-id"]


async def test_health_reports_configured_ai(make_app: Callable[..., FastAPI]) -> None:
    providers = (
        '[{"name":"local","model":"ollama/qwen2.5:14b","stream":true,"api_base":"http://h:11434"}]'
    )
    body = (await client(make_app(ai_providers=providers)).get("/api/v1/health")).json()
    assert body["ai"] == "configured"
    assert body["status"] == "ok"


async def test_health_degraded_on_bad_providers_and_unwritable_data_dir(
    make_app: Callable[..., FastAPI], tmp_path: Path
) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("")
    app = make_app(data_dir=blocker, ai_providers='[{"name":"x"}]')
    body = (await client(app).get("/api/v1/health")).json()
    assert body == {
        "status": "degraded",
        "version": VERSION,
        "data_dir_writable": False,
        "ai": "misconfigured",
    }


async def test_openapi_is_served(make_app: Callable[..., FastAPI]) -> None:
    response = await client(make_app()).get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


async def test_404_is_problem_details(make_app: Callable[..., FastAPI]) -> None:
    response = await client(make_app()).get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert_problem(response.json(), 404, "not_found")
    assert response.json()["request_id"] == response.headers["x-request-id"]


class _Body(BaseModel):
    text: str


def _with_test_routes(app: FastAPI) -> FastAPI:
    @app.post("/api/v1/_test/echo")
    def echo(body: _Body) -> _Body:
        return body

    @app.get("/api/v1/_test/boom")
    def boom() -> None:
        raise RuntimeError(f"exploded with {CANARY}")

    return app


async def test_422_is_problem_details_without_input_echo(make_app: Callable[..., FastAPI]) -> None:
    http = client(_with_test_routes(make_app()))
    response = await http.post("/api/v1/_test/echo", json={"text": 42, "secret": CANARY})
    assert response.status_code == 422
    body = response.json()
    assert_problem(body, 422, "validation_error")
    assert body["errors"] == [
        {"loc": ["body", "text"], "msg": "Input should be a valid string", "type": "string_type"}
    ]
    assert CANARY not in response.text


async def test_500_is_problem_details_without_internals(make_app: Callable[..., FastAPI]) -> None:
    http = client(_with_test_routes(make_app()))
    response = await http.get("/api/v1/_test/boom")
    assert response.status_code == 500
    assert_problem(response.json(), 500, "internal_error")
    assert "exploded" not in response.text


async def test_mutation_from_foreign_origin_is_rejected(make_app: Callable[..., FastAPI]) -> None:
    http = client(_with_test_routes(make_app()))
    response = await http.post(
        "/api/v1/_test/echo", json={"text": "hi"}, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert_problem(response.json(), 403, "origin_not_allowed")

    allowed = await http.post(
        "/api/v1/_test/echo", json={"text": "hi"}, headers={"Origin": "http://localhost:5173"}
    )
    assert allowed.status_code == 200


async def test_canary_key_never_appears_in_logs_or_responses(
    make_app: Callable[..., FastAPI],
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad_providers = (
        f'[{{"name":"x","api_key":"{CANARY}","bogus":1}},'
        f'{{"name":"y","model":"m","stream":true,"api_key":"{PLAIN_CANARY}"}}]'
    )
    http = client(_with_test_routes(make_app(ai_providers=bad_providers)))
    responses = [
        await http.get("/api/v1/health"),
        await http.get(f"/api/v1/missing/{CANARY}"),
        await http.post("/api/v1/_test/echo", json={"text": 1, "k": CANARY}),
        await http.get("/api/v1/_test/boom"),
    ]
    log = logging.getLogger("test")
    log.info("calling provider", extra={"headers": {"Authorization": f"Bearer {CANARY}"}})
    log.info("Authorization: Bearer abcdefgh12345678 and api_key=plain-value-123")
    log.info(f"provider echoed the raw key {PLAIN_CANARY}")  # no key=value context

    out = capsys.readouterr()
    logs = out.out + out.err
    assert CANARY not in logs
    assert PLAIN_CANARY not in logs
    assert "abcdefgh12345678" not in logs
    assert "plain-value-123" not in logs
    assert "***" in logs
    assert "AI_PROVIDERS.0.model" in logs  # field path is logged, value is not
    for response in responses:
        assert CANARY not in response.text


async def test_the_suite_wide_canary_watch_catches_a_leak(
    make_app: Callable[..., FastAPI], canary_leaks: list[str]
) -> None:
    """SEC-04: the watcher in `tests/conftest.py` checks every response of the suite; here it
    must notice a deliberate leak, also when the key is split across chunks."""
    from fastapi.responses import StreamingResponse

    app = make_app(gateway=FakeGateway({}))
    key = json.loads(app.state.settings.ai_providers)[0]["api_key"]
    assert key.startswith("sk-or-v1-suite-canary")

    @app.get("/api/v1/_test/leak")
    def leak() -> StreamingResponse:
        return StreamingResponse(iter([key[:10].encode(), key[10:].encode()]))

    await client(app).get("/api/v1/_test/leak")
    assert canary_leaks == ["GET /api/v1/_test/leak"]
    canary_leaks.clear()  # deliberate: the autouse check must not fail this test


async def test_oversized_request_bodies_are_refused_before_parsing(
    make_app: Callable[..., FastAPI],
) -> None:
    """B8 security review (Low): every body has a ceiling (16 MiB), not only uploads."""
    http = client(make_app())
    big = b'{"name": "' + b"x" * (16 * 1024 * 1024) + b'"}'
    response = await http.post(
        "/api/v1/world-profiles", content=big, headers={"Content-Type": "application/json"}
    )
    assert_problem(response.json(), 413, "payload_too_large")
