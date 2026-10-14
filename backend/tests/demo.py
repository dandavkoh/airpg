"""Deterministic demo campaign (NF-13), generated with FakeGateway through the real API: a new
game in the shipped `frontier-fantasy` profile, one turn with a check and one move.

    uv run python -m tests.demo /tmp/demo-data   # writes DATA_DIR/campaigns/valley-days
"""

import asyncio
import sys
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.ai.fake import FakeGateway
from app.core.settings import Settings
from app.main import create_app
from tests import scripts

DEMO_TURN = "I ask Hedda Brook what needs doing around the hamlet."


def script() -> dict[str, list[Any]]:
    turn = scripts.turn(
        "Hedda laughs and points at the mill. 'Start there, the keeper needs hands.'",
        scripts.intent("plausible", 10, scripts.check(skill="Charm", attribute="charisma")),
        scripts.changes({"type": "currency", "amount": 3}),
    )
    answers = scripts.new_game_answers()
    answers["generation"].append(scripts.dumps(scripts.details("Mill Keeper")))
    for purpose, entries in [*turn.items(), *scripts.memories().items()]:
        answers.setdefault(purpose, []).extend(entries)
    return answers


async def build(data_dir: Path) -> str:
    """Creates the demo campaign and returns its id."""
    app = create_app(
        Settings(  # type: ignore[call-arg]
            _env_file=None, data_dir=data_dir, ai_providers="", ai_background_enabled=False
        ),
        gateway=FakeGateway(script()),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://demo") as http:
        created = await http.post("/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST)
        created.raise_for_status()
        cid: str = created.json()["campaign"]["id"]
        turn = {"client_turn_id": "demo-1", "text": DEMO_TURN}
        (await http.post(f"/api/v1/campaigns/{cid}/turns", json=turn)).raise_for_status()
        await http.get(f"/api/v1/campaigns/{cid}/turns/demo-1/events")  # waits for the end
        scene = (await http.get(f"/api/v1/campaigns/{cid}/scene")).json()
        exit_id = next(e["id"] for e in scene["exits"] if e["to_location_id"] == "old-mill")
        moved = await http.post(f"/api/v1/campaigns/{cid}/move", json={"exit_id": exit_id})
        moved.raise_for_status()
    return cid


if __name__ == "__main__":
    print(asyncio.run(build(Path(sys.argv[1]))))
