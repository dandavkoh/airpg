from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

pytestmark = pytest.mark.anyio
CANARY = "sk-or-v1-canary-aihealth-0123456789"


async def get(app: FastAPI) -> dict[str, object]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/api/v1/ai/health")
    assert response.status_code == 200
    assert CANARY not in response.text and "secret.lan" not in response.text
    body: dict[str, object] = response.json()
    return body


@pytest.mark.feature("TI-05")
async def test_ai_health_lists_names_models_and_routes_but_no_secrets(
    make_app: Callable[..., FastAPI],
) -> None:
    providers = (
        f'[{{"name":"remote","model":"openrouter/x","stream":true,"api_base":"https://u:p@secret.lan/v1",'
        f'"api_key":"{CANARY}"}},{{"name":"local","model":"ollama/qwen2.5:14b","stream":true}}]'
    )
    body = await get(make_app(ai_providers=providers, ai_routes={"narration": "local"}))
    assert body == {
        "status": "configured",
        "providers": [
            {"name": "remote", "model": "openrouter/x"},
            {"name": "local", "model": "ollama/qwen2.5:14b"},
        ],
        "routes": {"narration": "local"},
        "errors": [],
    }


async def test_ai_health_reports_field_paths_only(make_app: Callable[..., FastAPI]) -> None:
    body = await get(make_app(ai_providers=f'[{{"name":"x","stream":true,"api_key":"{CANARY}"}}]'))
    assert body == {
        "status": "misconfigured",
        "providers": [],
        "routes": {},
        "errors": ["AI_PROVIDERS.0.model"],
    }
    body = await get(make_app())
    assert body["status"] == "unconfigured"
