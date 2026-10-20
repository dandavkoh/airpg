"""B5 smoke (roadmap B5 "mit Freigabe"): a whole new game, one turn and one move through the
real API with the first provider of AI_PROVIDERS. Run only with approval (AGENTS.md §2):

    RUN_EXTERNAL_AI_TESTS=1 uv run pytest tests/smoke/test_external_play.py -m external_ai -s

About 8 calls (new game 3, turn 3, move 1-2), several minutes with a slow model.
"""

import json
import os
import time
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.settings import Settings
from app.main import create_app

pytestmark = [
    pytest.mark.external_ai,
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.environ.get("RUN_EXTERNAL_AI_TESTS") != "1",
        reason="external AI calls need RUN_EXTERNAL_AI_TESTS=1 and approval (AGENTS.md §2)",
    ),
]
API = "/api/v1"


def show(name: str, started: float, **fields: object) -> None:
    extra = " ".join(f"{k}={json.dumps(v, ensure_ascii=False)[:300]}" for k, v in fields.items())
    print(f"SMOKE {name} seconds={time.perf_counter() - started:.0f} {extra}")


async def test_new_game_turn_and_move_against_the_real_provider(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)  # providers from .env
    if not settings.ai_providers.strip():
        pytest.skip("no provider configured in AI_PROVIDERS")
    first = json.loads(settings.ai_providers)[:1]
    one = settings.model_copy(update={"ai_providers": json.dumps(first)})
    app = create_app(one)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://smoke", timeout=None
    ) as http:
        t = time.perf_counter()
        body = {"name": "Smoke", "world_profile_id": "frontier-fantasy", "language": "de"}
        created = await http.post(f"{API}/campaigns", json=body)
        assert created.status_code == 201, created.text
        cid = created.json()["campaign"]["id"]
        show("new_game", t, intro=created.json()["intro"])

        t = time.perf_counter()
        text = "Ich schaue mich um und frage die nächste Person, was hier los ist."
        start = await http.post(
            f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "s1", "text": text}
        )
        assert start.status_code == 202, start.text
        await http.get(f"{API}/campaigns/{cid}/turns/s1/events")
        turn = (await http.get(f"{API}/campaigns/{cid}/turns/s1")).json()
        show(
            "turn",
            t,
            status=turn["status"],
            error=turn["error"],
            outcome=turn["outcome"],
            calls=[(c["purpose"], c["attempts"], c["latency_ms"]) for c in turn["ai_calls"]],
            applied=[a["change"]["type"] for a in turn["applied"]],
            rejected=[(r["change"]["type"], r["code"]) for r in turn["rejected"]],
            narration=turn["narration"],
        )
        assert turn["status"] == "completed"
        assert sum(c["attempts"] for c in turn["ai_calls"]) <= 3 * 4  # 3 calls, 3 repairs per call

        t = time.perf_counter()
        scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
        exit_id = scene["exits"][0]["id"]
        moved = await http.post(f"{API}/campaigns/{cid}/move", json={"exit_id": exit_id})
        assert moved.status_code == 200, moved.text
        show(
            "move",
            t,
            location=moved.json()["location"]["name"],
            present=[a["name"] for a in moved.json()["present"]],
        )
