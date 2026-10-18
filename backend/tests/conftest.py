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
_TOOL_DIRS |= {"node_modules", "dist", "test-results", "playwright-report", "coverage"}  # frontend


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


# SEC-04 (architecture §12): every app of the suite that plays with a scripted gateway also
# holds this key in AI_PROVIDERS; no response of any test may contain it.
CANARY = "sk-or-v1-suite-canary-5f2e9a71c3d84b06"
_LEAKS: list[str] = []


class _CanaryWatch:
    """Pure ASGI wrapper: scans status headers and every body chunk (SSE included)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        tail = b""

        async def watched(message: Any) -> None:
            nonlocal tail
            chunk = b"".join(b"".join(h) for h in message.get("headers", []))
            chunk += message.get("body", b"")
            seen = tail + chunk
            if CANARY.encode() in seen:
                _LEAKS.append(f"{scope.get('method')} {scope.get('path')}")
                seen = b""
            tail = seen[-len(CANARY) :]
            await send(message)

        await self.app(scope, receive, watched)


@pytest.fixture(autouse=True)
def canary_leaks() -> Iterator[list[str]]:
    _LEAKS.clear()
    yield _LEAKS
    assert not _LEAKS, f"the canary key leaked into responses: {_LEAKS}"


@pytest.fixture
def make_app(tmp_path: Path) -> Callable[..., FastAPI]:
    """App with isolated settings: no .env, data dir under tmp_path. Without a gateway no AI
    providers; with a scripted one, a provider entry that carries the canary key."""

    def factory(gateway: Any = None, budget: Any = None, **overrides: Any) -> FastAPI:
        # Background jobs are tested on their own (tests/integration/test_background.py).
        canary = f'[{{"name":"canary","model":"openai/canary","stream":true,"api_key":"{CANARY}"}}]'
        values: dict[str, Any] = {
            "data_dir": tmp_path / "data",
            "ai_providers": canary if gateway is not None else "",
            "ai_background_enabled": False,
        } | overrides
        app = create_app(Settings(_env_file=None, **values), gateway=gateway, budget=budget)
        app.add_middleware(_CanaryWatch)
        return app

    return factory


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
