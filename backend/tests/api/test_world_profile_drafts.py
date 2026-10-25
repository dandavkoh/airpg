"""World profile sections drafted by AI (FP-150)."""

import pytest

from app.ai.fake import FakeGateway
from tests import scripts
from tests.api.test_campaigns import API, MakeApp, client

pytestmark = pytest.mark.anyio

WORLD = {"id": "azeroth", "name": "Azeroth", "language": "de", "starting_currency": 25}


@pytest.mark.feature("FP-150")
async def test_drafted_factions_get_ids_and_relations_after_a_repair(make_app: MakeApp) -> None:
    horde = {"name": "Horde", "short_description": "Orcs and allies."}
    broken = {"factions": [horde | {"relations": [{"faction": "Scourge", "status": "hostile"}]}]}
    good = {
        "factions": [
            horde | {"relations": [{"faction": "Allianz", "status": "hostile"}]},
            {"name": "Allianz", "short_description": "Humans and allies.", "violence_level": 3},
        ]
    }
    fake = FakeGateway({"generation": [scripts.dumps(broken), scripts.dumps(good)]})
    http = client(make_app(gateway=fake))

    response = await http.post(
        f"{API}/world-profiles/generate/factions",
        json={"profile": WORLD, "instructions": "Die zwei Fraktionen aus WoW"},
    )

    assert response.status_code == 200, response.text
    profile = response.json()
    assert [(f["id"], f["name"]) for f in profile["default_factions"]] == [
        ("horde", "Horde"),
        ("allianz", "Allianz"),
    ]
    assert profile["default_factions"][0]["relations"] == {
        "allianz": {"status": "hostile", "notes": ""}
    }
    assert profile["starting_currency"] == 25  # the rest of the profile stays
    prompt = fake.requests[0].messages[0].content
    assert "Die zwei Fraktionen aus WoW" in prompt and "Azeroth" in prompt
    assert "unknown related faction 'Scourge'" in fake.requests[1].messages[-1].content


@pytest.mark.feature("FP-150")
async def test_a_drafted_section_patches_only_its_fields(make_app: MakeApp) -> None:
    draft = {
        "default_player_name": "Thrall",
        "default_player_description": "Ein junger Orc.",
        "available_classes": ["Krieger", "Schamane"],
        "available_races": ["Orc"],
    }
    fake = FakeGateway({"generation": [scripts.dumps(draft)]})
    http = client(make_app(gateway=fake))

    response = await http.post(f"{API}/world-profiles/generate/player", json={"profile": WORLD})

    assert response.status_code == 200, response.text
    profile = response.json()
    assert profile["default_player_name"] == "Thrall"
    assert profile["available_classes"] == ["Krieger", "Schamane"]
    assert profile["name"] == "Azeroth" and profile["starting_currency"] == 25
    unknown = await http.post(f"{API}/world-profiles/generate/images", json={"profile": WORLD})
    assert unknown.status_code == 422
