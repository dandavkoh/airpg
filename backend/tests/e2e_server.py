"""Backend for the frontend E2E suite (F2): the real app with the fake AI (architecture §14).

Starts only with `APP_ENV=test` and `AI_FAKE_SCRIPT`; the file lives in `tests/`, which only the
`e2e` image target copies (compose.e2e.yaml), never `runtime`, so the fake cannot be switched on in
production.

    APP_ENV=test AI_FAKE_SCRIPT=/tmp/e2e/fake-ai.json DATA_DIR=/tmp/e2e/data \
        uv run python -m tests.e2e_server [--write-script]

`--write-script` first writes the script (`script()`) to `AI_FAKE_SCRIPT`. The answers repeat
(`CyclingFake`), so the E2E tests may start games, play turns and move in any order and number.
No `.env` is read and `AI_PROVIDERS` stays empty: no real provider can be reached.
"""

import base64
import json
import os
import re
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from app.ai.fake import FakeGateway
from app.ai.gateway import StructuredRequest, TextRequest
from app.core.settings import Settings
from app.main import create_app
from tests import scripts
from tests.api.test_images import png

DEFAULT_PORT = 8765
NARRATION = [  # intro and turns share the purpose; any of them may come first
    scripts.INTRO,
    "The mill wheel turns slowly. Somewhere a dog barks twice.",
    "A cart rattles past on the river road, loaded with sacks of grain.",
]
COIN = {"type": "item_appear", "name": "Copper Coin", "actor_id": "player"}
HELM = {  # every generated place has one to pick up and wear (F5)
    "name": "Iron Helm",
    "description": "Dented, but it fits.",
    "item_type": "armor",
    "gear_slot": "head",
}
QUEST = {
    "type": "quest_received",
    "name": "Lost Lamb {n}",
    "description": "A lamb strayed towards the river.",
    "objectives": ["Find the lamb", "Bring it home"],
    "reward_xp": 10,
}
# "I attack" starts a fight with whoever is listed first among the present characters (`{npc}`),
# who strikes back in the NPC turn (S26)
ATTACK = {
    "targets": [{"target_id": "{npc}"}],
    "attack_skill": "Melee Combat",
    "damage_attribute": "strength",
}
FIGHT = scripts.dumps(
    {
        "reason": "A fight.",
        "type": "plausible",
        "minutes": 1,
        "attacks": [ATTACK | {"attacker_id": "player"}],
    }
)
STRIKE_BACK = scripts.dumps(
    {
        "actions": [
            {
                "actor_id": "{npc}",
                "action": "Strikes back.",
                "attack": ATTACK | {"attacker_id": "{npc}", "targets": [{"target_id": "player"}]},
            }
        ]
    }
)
# crafting always works (trivial check) and makes a whistle from nothing; the first trade with
# anyone refreshes their stock with a honey jar and buys the start kit's bread (S31)
CRAFT_CHECK = {
    "reason": "Simple work.",
    "type": "plausible",
    "check": {"reason": "Handiwork.", "skill": "Crafting", "attribute": "dexterity"}
    | {"difficulty": "trivial"},
}
CRAFT_RESULT = {
    "consumed_ids": [],
    "created": [{"name": "Twig Whistle {n}", "description": "It whistles."}],
    "minutes": 20,
    "prose": "You carve a small whistle.",
}
PRICES = {
    "merchant_currency": 20,
    "buys": [{"thing_id": "bread-loaf", "unit_price": 2}],
    "new_stock": [{"name": "Honey Jar {n}", "description": "Sweet.", "unit_price": 3}],
}
SUGGESTIONS = ["Ask Hedda about the mill.", "Follow the river road.", "Rest on a bench."]
# studying the scroll teaches "Spark", and "I cast" casts it (S33)
SPARK = {
    "type": "spell_learned",
    "actor_id": "player",
    "name": "Spark",
    "description": "A spark leaps from the fingertips.",
    "level": 1,
    "mana_usage": "low",
    "effect_summary": "Lights a small fire.",
}
CAST = {"reason": "Magic.", "type": "plausible", "minutes": 1, "spell": "Spark"}
# the part of a prompt about this turn: earlier turns sit in the game state above it
CURRENT = re.compile(r"<(playerAction|narration)>(.*?)</\1>", re.S)
FIRST_CHARACTER = re.compile(r"<characters>\s*- \[([^\]]+)\]")
ABILITIES = [  # six options per level; `{n}` keeps them new at every level
    {"name": f"{name} {{n}}", "description": f"{name}.", "type": kind}
    for name, kind in (
        ("Iron Lungs", "Passive"),
        ("Night Eyes", "Passive"),
        ("Steady Hands", "Active"),
        ("Wolf Tongue", "Active"),
        ("Long Stride", "Triggered"),
        ("Calm Mind", "Triggered"),
    )
]


class CyclingFake(FakeGateway):
    """Answers per purpose, or per `purpose:Schema` when the script has that key, in a cycle.

    A key `purpose#words` wins when the newest user message contains the words – only its
    `<playerAction>` or `<narration>` block when it has one, so earlier turns in the game state
    do not trigger it again – and a test can ask for a special answer by what the player
    types or the narration says.
    `{n}` in an answer becomes how often its key was asked, so generated names stay unique
    within a campaign (the generator rejects a second "Hedda Brook"). `{npc}` becomes the id of
    the first present character in the prompt, whose id the script cannot know.
    """

    def __init__(self, script: dict[str, list[str]]) -> None:
        super().__init__(script)
        self._asked: dict[str, int] = {}

    def _pop(self, req: TextRequest) -> str:
        self.requests.append(req)
        structured = isinstance(req, StructuredRequest)
        schema = f"{req.purpose}:{req.schema.__name__}" if structured else ""
        key = schema if schema in self._script else req.purpose
        newest = next((m.content for m in reversed(req.messages) if m.role == "user"), "")
        current = CURRENT.findall(newest)
        if current:  # only this turn's action or narration, not the history above it
            newest = current[-1][1]
        key = next(
            (k for k in self._script if k.startswith(f"{key}#") and k.split("#", 1)[1] in newest),
            key,
        )
        entries = self._script.get(key)
        if not entries:
            raise AssertionError(f"CyclingFake: no scripted answer for {key!r}")
        self._asked[key] = n = self._asked.get(key, 0) + 1
        answer = entries[(n - 1) % len(entries)].replace("{n}", str(n))
        if "{npc}" in answer:
            found = (FIRST_CHARACTER.search(m.content) for m in req.messages)
            npc = next((m.group(1) for m in found if m), None)
            if npc is None:
                raise AssertionError(f"CyclingFake: {key!r} needs a present character")
            answer = answer.replace("{npc}", npc)
        return answer


def script() -> dict[str, list[dict[str, str]]]:
    """`FakeGateway.from_file` format: new games, turns with a check, moves to new places."""
    region, kit, _ = scripts.new_game_script()
    location = scripts.details("Hedda Brook {n}")
    location["things"].append(HELM)
    answers = {
        "generation:StartRegionPlan": [region],
        "generation:StartKit": [kit],
        "generation:LocationDetails": [scripts.dumps(location)],
        "narration": NARRATION,
        "intent": [scripts.intent("plausible", 10, scripts.check())],
        "extraction": [scripts.changes(COIN, {"type": "currency", "amount": 2})],
        # asking "for work" is narrated as an offer, which the extraction turns into a quest
        "narration#for work": ["Hedda sighs. Her lost lamb strayed towards the river."],
        "extraction#lost lamb": [scripts.changes(QUEST)],
        "abilities": [scripts.dumps({"abilities": ABILITIES})],
        "intent#I attack": [FIGHT],
        "crafting:CraftCheck": [scripts.dumps(CRAFT_CHECK)],
        "crafting:CraftResult": [scripts.dumps(CRAFT_RESULT)],
        "barter": [scripts.dumps(PRICES)],
        "narration#study the scroll": ["You read the scroll; the word for spark settles in."],
        "extraction#word for spark": [scripts.changes(SPARK)],
        "intent#I cast": [scripts.dumps(CAST)],
        "suggestions": [scripts.dumps({"actions": SUGGESTIONS})],
        "npc_turns": [STRIKE_BACK],
        "npc_narration": [scripts.dumps({"prose": "The blow is answered at once.", "changes": []})],
        "housekeeping": [scripts.dumps({"changes": []})],
        "npc_memories": [scripts.dumps({"npcs": []})],
        # F7: pictures on request; the fake paints a 1x1 PNG
        "image_prompt": ["A small watercolour."],
        "image": [base64.b64encode(png()).decode()],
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
    host = os.environ.get("E2E_BACKEND_HOST", "127.0.0.1")  # 0.0.0.0 only in the e2e image
    uvicorn.run(build(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
