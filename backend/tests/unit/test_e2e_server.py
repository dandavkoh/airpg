"""E2E backend launcher (F2): fake AI only in a test environment, never a real provider."""

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from tests import e2e_server, scripts
from tests.api.test_turns import play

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
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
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


@pytest.mark.feature("FP-140")
async def test_the_cycling_script_plays_turns_and_moves_in_any_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        for name in ("First Light", "Second Wind"):
            created = await http.post(
                "/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST | {"name": name}
            )
            cid = created.json()["campaign"]["id"]
            for i in range(4):  # the fourth turn adds the housekeeping call
                turn, _ = await play(http, cid, "I look around.", f"t{i}")
                assert turn["status"] == "completed" and turn["roll"], turn
            for _ in range(2):  # each move generates a new place with a new name
                scene = (await http.get(f"/api/v1/campaigns/{cid}/scene")).json()
                unexplored = next(e for e in scene["exits"] if not e["explored"])
                moved = await http.post(
                    f"/api/v1/campaigns/{cid}/move", json={"exit_id": unexplored["id"]}
                )
                assert moved.status_code == 200, moved.text


@pytest.mark.feature("FP-043")
@pytest.mark.feature("FP-090")
@pytest.mark.feature("FP-034")
async def test_the_script_has_gear_to_find_quests_to_take_and_abilities_to_choose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        created = await http.post("/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST)
        url = f"/api/v1/campaigns/{created.json()['campaign']['id']}"
        scene = (await http.get(f"{url}/scene")).json()
        helm = next(s["thing"] for s in scene["things"] if s["thing"]["name"] == "Iron Helm")
        assert helm["gear_slot"] == "head"

        turn, _ = await play(http, url.rsplit("/", 1)[1], "I look around.", "plain")
        assert (await http.get(f"{url}/quest-offers")).json() == []  # only when asked
        turn, _ = await play(http, url.rsplit("/", 1)[1], "I ask Hedda for work.", "work")
        assert turn["status"] == "completed", turn
        assert [q["name"] for q in (await http.get(f"{url}/quest-offers")).json()] == [
            "Lost Lamb 1"
        ]
        offer = (await http.get(f"{url}/quest-offers")).json()[0]["id"]
        answer = await http.post(f"{url}/quest-offers/{offer}", json={"accept": True})
        assert answer.status_code == 200, answer.text
        turn, _ = await play(http, url.rsplit("/", 1)[1], "I look around again.", "again")
        assert turn["status"] == "completed", turn
        # S37: only the turn that asks for work brings the offer, not every later one
        assert (await http.get(f"{url}/quest-offers")).json() == []
        suggested = await http.post(f"{url}/action-suggestions")
        assert suggested.status_code == 200, suggested.text
        assert len(suggested.json()["actions"]) == 3

        rules = (await http.get(f"{url}/rules")).json() | {"game_master_mode": True}
        assert (await http.put(f"{url}/rules", json=rules)).status_code == 200
        tool = {"type": "set_level", "level": 3}
        assert (await http.post(f"{url}/admin/commands", json=tool)).status_code == 200
        for level in (2, 3):
            options = (await http.post(f"{url}/player/ability-selection/options")).json()
            assert options["level"] == level and len(options["options"]) == 6
            names = [o["name"] for o in options["options"][:3]]
            chosen = await http.post(
                f"{url}/player/ability-selection", json={"level": level, "selected": names}
            )
            assert chosen.status_code == 200, chosen.text
        assert (await http.get(f"{url}/player/ability-selection")).json() is None


@pytest.mark.feature("FP-095")
@pytest.mark.feature("FP-096")
async def test_the_script_fights_whoever_is_present_and_the_npc_strikes_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        created = await http.post("/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST)
        cid = created.json()["campaign"]["id"]
        url = f"/api/v1/campaigns/{cid}"
        npc = (await http.get(f"{url}/scene")).json()["present"][0]["id"]
        # a hostile opponent keeps the fight going (game master edit, FP-050)
        rules = (await http.get(f"{url}/rules")).json() | {"game_master_mode": True}
        assert (await http.put(f"{url}/rules", json=rules)).status_code == 200
        edit = await http.put(f"{url}/npcs/{npc}", json={"is_hostile": True})
        assert edit.status_code == 200, edit.text
        turn, _ = await play(http, cid, "I attack Hedda.", "fight")
        assert turn["status"] == "completed", turn
        (attack,) = turn["attacks"]
        assert (attack["attacker_id"], attack["target_id"]) == ("player", npc)
        assert turn["npc_turns"]["prose"]
        assert [a["attacker_id"] for a in turn["npc_turns"]["attacks"]] == [npc]
        assert (await http.get(f"{url}/scene")).json()["in_combat"] is True


@pytest.mark.feature("FP-083")
@pytest.mark.feature("FP-084")
async def test_the_script_crafts_from_nothing_and_a_merchant_buys_bread_and_sells_honey(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        created = await http.post("/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST)
        url = f"/api/v1/campaigns/{created.json()['campaign']['id']}"
        crafted = await http.post(f"{url}/craft", json={"intended_name": "Whistle"})
        assert crafted.status_code == 200, crafted.text
        assert crafted.json()["plausible"] and len(crafted.json()["created_ids"]) == 1

        npc = (await http.get(f"{url}/scene")).json()["present"][0]["id"]
        started = await http.post(f"{url}/npcs/{npc}/trade")
        assert started.status_code == 200, started.text
        session = started.json()
        assert [o["thing"]["id"] for o in session["buys"]] == ["bread-loaf"]
        (honey,) = session["sells"]
        trade = {
            "player_items": [{"thing_id": "bread-loaf", "count": 1}],
            "merchant_items": [{"thing_id": honey["thing"]["id"], "count": 1}],
        }
        done = await http.post(f"{url}/trade/{session['session_id']}/commit", json=trade)
        assert done.status_code == 200, done.text
        assert done.json()["settlement"]["player_pays"] == 1  # 3 for the honey, 2 for the bread


@pytest.mark.feature("FP-182")
async def test_the_script_teaches_spark_from_a_scroll_and_casts_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake.json"
    fake.write_text(json.dumps(e2e_server.script()), encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_FAKE_SCRIPT", str(fake))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    app = e2e_server.build()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://e2e") as http:
        created = await http.post("/api/v1/campaigns", json=scripts.NEW_GAME_REQUEST)
        cid = created.json()["campaign"]["id"]
        url = f"/api/v1/campaigns/{cid}"
        turn, _ = await play(http, cid, "I study the scroll.", "study")
        assert turn["status"] == "completed", turn
        sheet = (await http.get(f"{url}/player/sheet")).json()
        assert [line["spell"]["name"] for line in sheet["spells"]] == ["Spark"]

        rules = (await http.get(f"{url}/rules")).json() | {"game_master_mode": True}
        assert (await http.put(f"{url}/rules", json=rules)).status_code == 200
        mana = {"type": "set_need", "bar_id": "mana", "value": 50}
        assert (await http.post(f"{url}/admin/commands", json=mana)).status_code == 200
        turn, _ = await play(http, cid, "I cast Spark.", "cast")
        assert turn["status"] == "completed", turn
        assert turn["spell"]["cast"] is True and turn["spell"]["name"] == "Spark"
