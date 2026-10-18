"""E2E backend launcher (F2): fake AI only in a test environment, never a real provider."""

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from tests import e2e_server, scripts

pytestmark = pytest.mark.anyio


@pytest.mark.feature("FP-117")
def test_refuses_without_a_test_environment_and_a_fake_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(tmp_path / "fake.json"))
    with pytest.raises(SystemExit):
        e2e_server.build()
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(SystemExit):
        e2e_server.build()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("AI_FAKE_SCRIPT")
    with pytest.raises(SystemExit):
        e2e_server.build()


@pytest.mark.feature("FP-117")
async def test_the_written_script_starts_several_new_games_without_a_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script(games=2)), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AI_PROVIDERS", '[{"name": "real", "model": "x/y", "api_key": "sk-never"}]')
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        assert (await http.get("/api/v1/ai/health")).json()["status"] == "unconfigured"
        for name in ("First Light", "Second Wind"):
            created = await http.post(
                "/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST | {"name": name}
            )
            assert created.status_code == 201, created.text
        names = [c["name"] for c in (await http.get("/api/v1/campaigns")).json()]
    assert sorted(names) == ["First Light", "Second Wind"]
    assert (tmp_path / "data" / "campaigns").is_dir()
