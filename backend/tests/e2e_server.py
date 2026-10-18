"""Backend for the frontend E2E suite (F2): the real app with the fake AI (architecture §14).

Starts only with `APP_ENV=test` and `AI_FAKE_SCRIPT`; the file lives in `tests/`, which the
Docker image never copies, so the fake cannot be switched on in production.

    APP_ENV=test AI_FAKE_SCRIPT=/tmp/e2e/fake-ai.json DATA_DIR=/tmp/e2e/data \
        uv run python -m tests.e2e_server [--write-script]

`--write-script` first writes the script (`script()`) to `AI_FAKE_SCRIPT`. The answers repeat
(`CyclingFake`), so the E2E tests may start games, play turns and move in any order and number.
No `.env` is read and `AI_PROVIDERS` stays empty: no real provider can be reached.
"""

import json
import os
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from app.ai.fake import FakeGateway
from app.ai.gateway import StructuredRequest, TextRequest
from app.core.settings import Settings
from app.main import create_app
from tests import scripts

DEFAULT_PORT = 8765
NARRATION = [  # intro and turns share the purpose; any of them may come first
    scripts.INTRO,
    "The mill wheel turns slowly. Somewhere a dog barks twice.",
    "A cart rattles past on the river road, loaded with sacks of grain.",
]
COIN = {"type": "item_appear", "name": "Copper Coin", "actor_id": "player"}


class CyclingFake(FakeGateway):
    """Answers per purpose, or per `purpose:Schema` when the script has that key, in a cycle.

    `{n}` in an answer becomes how often its key was asked, so generated names stay unique
    within a campaign (the generator rejects a second "Hedda Brook").
    """

    def __init__(self, script: dict[str, list[str]]) -> None:
        super().__init__(script)
        self._asked: dict[str, int] = {}

    def _pop(self, req: TextRequest) -> str:
        self.requests.append(req)
        structured = isinstance(req, StructuredRequest)
        schema = f"{req.purpose}:{req.schema.__name__}" if structured else ""
        key = schema if schema in self._script else req.purpose
        entries = self._script.get(key)
        if not entries:
            raise AssertionError(f"CyclingFake: no scripted answer for {key!r}")
        self._asked[key] = n = self._asked.get(key, 0) + 1
        return entries[(n - 1) % len(entries)].replace("{n}", str(n))


def script() -> dict[str, list[dict[str, str]]]:
    """`FakeGateway.from_file` format: new games, turns with a check, moves to new places."""
    region, kit, _ = scripts.new_game_script()
    answers = {
        "generation:StartRegionPlan": [region],
        "generation:StartKit": [kit],
        "generation:LocationDetails": [scripts.dumps(scripts.details("Hedda Brook {n}"))],
        "narration": NARRATION,
        "intent": [scripts.intent("plausible", 10, scripts.check())],
        "extraction": [scripts.changes(COIN, {"type": "currency", "amount": 2})],
        "housekeeping": [scripts.dumps({"changes": []})],
        "npc_memories": [scripts.dumps({"npcs": []})],
    }
    return {key: [{"text": text} for text in texts] for key, texts in answers.items()}


def build() -> FastAPI:
    """The app from the environment; refuses anything but `APP_ENV=test` with a fake script.

    `DATA_DIR` and `ALLOWED_ORIGINS` come from the environment as usual; the provider list and
    background jobs are fixed off, whatever the environment says.
    """
    fake = os.environ.get("AI_FAKE_SCRIPT")
    if os.environ.get("APP_ENV") != "test" or not fake:
        raise SystemExit("e2e_server needs APP_ENV=test and AI_FAKE_SCRIPT")
    settings = Settings(_env_file=None, ai_providers="", ai_background_enabled=False)  # type: ignore[call-arg]
    raw: dict[str, list[dict[str, str]]] = json.loads(Path(fake).read_text(encoding="utf-8"))
    gateway = CyclingFake({key: [e["text"] for e in entries] for key, entries in raw.items()})
    return create_app(settings, gateway=gateway)


def main(argv: list[str]) -> None:
    fake = os.environ.get("AI_FAKE_SCRIPT")
    if "--write-script" in argv and fake:
        Path(fake).write_text(json.dumps(script()), encoding="utf-8")
    port = int(os.environ.get("E2E_BACKEND_PORT", DEFAULT_PORT))
    uvicorn.run(build(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
