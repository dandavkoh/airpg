"""Backend for the frontend E2E suite (F2): the real app with the fake AI (architecture §14).

Starts only with `APP_ENV=test` and `AI_FAKE_SCRIPT`; the file lives in `tests/`, which the
Docker image never copies, so the fake cannot be switched on in production.

    APP_ENV=test AI_FAKE_SCRIPT=/tmp/e2e/fake-ai.json DATA_DIR=/tmp/e2e/data \
        uv run python -m tests.e2e_server [--write-script]

`--write-script` first writes a script with answers for `GAMES` new games to `AI_FAKE_SCRIPT`.
No `.env` is read and `AI_PROVIDERS` stays empty: no real provider can be reached.
"""

import json
import os
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from app.ai.fake import FakeGateway
from app.core.settings import Settings
from app.main import create_app
from tests import scripts

GAMES = 10  # new games one E2E run may start; each consumes one set of answers
DEFAULT_PORT = 8765


def script(games: int = GAMES) -> dict[str, list[dict[str, str]]]:
    """`FakeGateway.from_file` format with the answers for `games` calls of `POST /campaigns`."""
    answers: dict[str, list[dict[str, str]]] = {}
    for _ in range(games):
        for purpose, entries in scripts.new_game_answers().items():
            answers.setdefault(purpose, []).extend({"text": text} for text in entries)
    return answers


def build() -> FastAPI:
    """The app from the environment; refuses anything but `APP_ENV=test` with a fake script.

    `DATA_DIR` and `ALLOWED_ORIGINS` come from the environment as usual; the provider list and
    background jobs are fixed off, whatever the environment says.
    """
    fake = os.environ.get("AI_FAKE_SCRIPT")
    if os.environ.get("APP_ENV") != "test" or not fake:
        raise SystemExit("e2e_server needs APP_ENV=test and AI_FAKE_SCRIPT")
    settings = Settings(_env_file=None, ai_providers="", ai_background_enabled=False)  # type: ignore[call-arg]
    return create_app(settings, gateway=FakeGateway.from_file(Path(fake)))


def main(argv: list[str]) -> None:
    fake = os.environ.get("AI_FAKE_SCRIPT")
    if "--write-script" in argv and fake:
        Path(fake).write_text(json.dumps(script()), encoding="utf-8")
    port = int(os.environ.get("E2E_BACKEND_PORT", DEFAULT_PORT))
    uvicorn.run(build(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
