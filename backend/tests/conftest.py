import os
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from app.core.settings import Settings
from app.main import create_app

REPO = Path(__file__).resolve().parents[2]
_TOOL_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def _repo_files() -> dict[Path, tuple[int, int]]:
    files = {}
    for root, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in _TOOL_DIRS]
        for name in names:
            if not name.startswith(".coverage"):
                stat = (Path(root) / name).stat()
                files[Path(root) / name] = (stat.st_mtime_ns, stat.st_size)
    return files


@pytest.fixture(autouse=True, scope="session")
def _no_writes_outside_tmp_path() -> Iterator[None]:
    """Tests write only below `tmp_path` (backend/AGENTS.md §6); this fails the session
    if any file in the repository (backend, legacy, docs) was created or changed."""
    before = _repo_files()
    yield
    after = _repo_files()
    changed = sorted(str(p) for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    assert not changed, f"tests wrote outside tmp_path: {changed[:10]}"


@pytest.fixture(autouse=True)
def _block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[object]]:
    """Refuses DNS and connects. Attempts are also recorded and fail the test at teardown,
    because a library may swallow the error (LiteLLM turns it into AIUnavailable)."""
    attempts: list[object] = []
    if request.node.get_closest_marker("external_ai"):
        yield attempts
        return

    def refuse(*args: object, **kwargs: object) -> None:
        attempts.append(args[1:] or args)
        raise RuntimeError("network access is blocked in the offline test suite")

    real_connect, real_socketpair = socket.socket.connect, socket.socketpair

    def local_socketpair(*args: Any, **kwargs: Any) -> tuple[socket.socket, socket.socket]:
        # Windows asyncio builds its self-pipe as a loopback pair (`_fallback_socketpair`).
        with monkeypatch.context() as m:
            m.setattr(socket.socket, "connect", real_connect)
            return real_socketpair(*args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "socketpair", local_socketpair)
    yield attempts
    assert not attempts, f"test tried to reach the network: {attempts}"


@pytest.fixture
def make_app(tmp_path: Path) -> Callable[..., FastAPI]:
    """App with isolated settings: no .env, data dir under tmp_path, no AI providers."""

    def factory(gateway: Any = None, budget: Any = None, **overrides: Any) -> FastAPI:
        # Background jobs are tested on their own (tests/integration/test_background.py).
        values: dict[str, Any] = {
            "data_dir": tmp_path / "data",
            "ai_providers": "",
            "ai_background_enabled": False,
        } | overrides
        return create_app(Settings(_env_file=None, **values), gateway=gateway, budget=budget)

    return factory


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
