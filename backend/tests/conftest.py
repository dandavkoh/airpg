import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from app.core.settings import Settings
from app.main import create_app


@pytest.fixture(autouse=True)
def _block_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.node.get_closest_marker("external_ai"):
        return

    def refuse(*args: object, **kwargs: object) -> None:
        raise RuntimeError("network access is blocked in the offline test suite")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture
def make_app(tmp_path: Path) -> Callable[..., FastAPI]:
    """App with isolated settings: no .env, data dir under tmp_path, no AI providers."""

    def factory(**overrides: Any) -> FastAPI:
        values: dict[str, Any] = {"data_dir": tmp_path / "data", "ai_providers": ""} | overrides
        return create_app(Settings(_env_file=None, **values))

    return factory


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
