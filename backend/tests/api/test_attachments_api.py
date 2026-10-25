"""Spells in turns, modules and implants over the API (FP-180, FP-181, FP-182)."""

import pytest
from fastapi import FastAPI

from app.application.campaign_service import CampaignService
from app.domain.characters.spells import ManaUsage, Spell
from app.domain.items.thing import ModuleSlot, Thing
from app.domain.rules.campaign import CampaignRules
from tests import scripts
from tests.api.test_turns import API, MakeApp, play, started, state

pytestmark = pytest.mark.anyio


def equip_magic(app: FastAPI, cid: str, mana: float) -> None:
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    player = s.actors["player"]
    player.spells = [
        Spell(
            id="frost",
            name="Frost Touch",
            description="Cold.",
            mana_usage=ManaUsage.MEDIUM,
            effect_summary="Chills a target.",
        )
    ]
    player.need_bars["mana"] = mana
    s.things["focus"] = Thing(
        id="focus", name="Focus Rod", gear_slot="hands", module_slots=[ModuleSlot(type="module")]
    )
    s.things["gem"] = Thing(
        id="gem", name="Gem", module_type="module", attribute_bonuses={"intelligence": 1}
    )
    s.things["tap"] = Thing(id="tap", name="Neural Tap", implant_slot="neural")
    player.inventory |= {"focus": 1, "gem": 1, "tap": 1}
    service.repo.save(cid, s, campaign.version)


def cast(minutes: int = 1) -> str:
    return scripts.dumps(
        {"reason": "Magic.", "type": "trivial", "minutes": minutes, "spell": "frost touch"}
    )


@pytest.mark.feature("FP-182")
async def test_casting_pays_the_cost_and_too_little_mana_fails_the_action(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("Frost spreads.", cast(0)),
        scripts.turn("Nothing happens.", cast(0)),
    )
    equip_magic(app, cid, mana=35)
    first, _ = await play(http, cid, "I cast Frost Touch on the barrel.", "t1")
    assert first["spell"]["cast"] and first["spell"]["cost"] == 25  # medium, at any level
    assert state(app, cid).actors["player"].need_bars["mana"] == 10
    narration = [r for r in fake.requests if r.purpose == "narration"][-1].messages[0].content
    assert "casts Frost Touch: Chills a target." in narration
    second, _ = await play(http, cid, "Again!", "t2")
    assert not second["spell"]["cast"] and second["outcome"] == "implausible_failure"
    assert "not enough mana" in second["notes"][0]
    assert state(app, cid).actors["player"].need_bars["mana"] == 10


@pytest.mark.feature("FP-180")
@pytest.mark.feature("FP-181")
async def test_module_and_implant_endpoints(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    equip_magic(app, cid, mana=0)
    base = f"/api/v1/campaigns/{cid}"
    fitted = await http.post(f"{base}/things/focus/modules", json={"module_id": "gem"})
    assert fitted.status_code == 200, fitted.text
    assert fitted.json()["player"]["inventory"]["gem"] == 1
    assert state(app, cid).things["focus"].installed_module_ids == ["gem"]
    full = await http.post(f"{base}/things/focus/modules", json={"module_id": "gem"})
    assert full.status_code == 422
    out = await http.delete(f"{base}/things/focus/modules/gem")
    assert out.status_code == 200 and state(app, cid).things["focus"].installed_module_ids == []
    implanted = await http.post(f"{base}/player/implants", json={"item_id": "tap"})
    assert implanted.json()["implants"] == {"neural": ["tap"]}
    removed = await http.delete(f"{base}/player/implants/tap")
    assert removed.json()["implants"] == {}


@pytest.mark.feature("FP-182")
async def test_a_spell_is_edited_and_the_scene_lists_spells_with_their_cost(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(make_app)
    equip_magic(app, cid, mana=20)
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert [(s["spell"]["id"], s["cost"], s["affordable"]) for s in scene["spells"]] == [
        ("frost", 25, False)
    ]
    text = {
        "name": "Rime Touch",
        "description": "Frost on the fingers.",
        "effect_summary": "Chills a target.",
        "mana_usage": "low",
    }
    edited = await http.put(f"{API}/campaigns/{cid}/player/spells/frost", json=text)
    assert edited.status_code == 200, edited.text
    assert [s["name"] for s in edited.json()["spells"]] == ["Rime Touch"]
    scene = (await http.get(f"{API}/campaigns/{cid}/scene")).json()
    assert [(s["spell"]["id"], s["cost"], s["affordable"]) for s in scene["spells"]] == [
        ("frost", 10, True)
    ]
    before = state(app, cid)
    gone = await http.put(f"{API}/campaigns/{cid}/player/spells/ghost", json=text)
    empty = await http.put(f"{API}/campaigns/{cid}/player/spells/frost", json=text | {"name": ""})
    assert (gone.status_code, empty.status_code) == (422, 422)
    assert state(app, cid) == before


@pytest.mark.feature("FP-038")
async def test_the_player_adds_edits_and_removes_a_status_effect(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    base = f"{API}/campaigns/{cid}/player/status-effects"
    added = await http.post(base, json={"name": "Blessed", "description": "A priest's blessing."})
    assert added.status_code == 200, added.text
    [effect] = added.json()["status_effects"]
    assert (effect["id"], effect["remaining_minutes"]) == ("blessed", None)
    text = {"name": "Blessed", "description": "Fading.", "remaining_minutes": 60}
    edited = await http.put(f"{base}/blessed", json=text)
    assert edited.json()["status_effects"][0]["remaining_minutes"] == 60
    before = state(app, cid)
    gone = await http.put(f"{base}/ghost", json=text)
    empty = await http.post(base, json={"name": "", "description": "x"})
    assert (gone.status_code, empty.status_code) == (422, 422)
    assert state(app, cid) == before
    removed = await http.delete(f"{base}/blessed")
    assert removed.json()["status_effects"] == []


@pytest.mark.feature("FP-033")
async def test_resets_free_points_and_forget_abilities_and_spells(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    equip_magic(app, cid, mana=20)
    base = f"{API}/campaigns/{cid}/player"
    reset = await http.post(f"{base}/points/reset")
    assert reset.status_code == 200, reset.text
    assert set(reset.json()["attributes"].values()) == {10}
    assert set(reset.json()["skills"].values()) == {1}
    points = (await http.get(f"{API}/campaigns/{cid}/actors/player/points")).json()
    assert points["attribute_remaining"] == points["attribute_total"] > 0
    raised = await http.post(f"{base}/attributes/strength/increase")
    assert raised.json()["attributes"]["strength"] == 11
    assert (await http.post(f"{base}/spells/reset")).json()["spells"] == []
    assert (await http.post(f"{base}/abilities/reset")).json()["abilities"] == []
    selection = (await http.get(f"{base}/ability-selection")).json()
    assert selection["level"] == 1


@pytest.mark.feature("FP-034")
async def test_abilities_and_spells_are_added_and_forgotten(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    base = f"{API}/campaigns/{cid}/player"
    ability = {
        "name": "Tin Ear",
        "description": "Hears metal.",
        "short_description": "",
        "type": "Passive",
    }
    added = await http.post(f"{base}/abilities", json=ability)
    assert added.status_code == 200, added.text
    assert "Tin Ear" in [a["name"] for a in added.json()["abilities"]]
    forgotten = await http.delete(f"{base}/abilities", params={"name": "tin ear"})
    assert "Tin Ear" not in [a["name"] for a in forgotten.json()["abilities"]]
    spell = {
        "name": "Glimmer",
        "description": "Light.",
        "effect_summary": "Lights.",
        "mana_usage": "low",
    }
    learned = await http.post(f"{base}/spells", json=spell)
    [glimmer] = [s for s in learned.json()["spells"] if s["name"] == "Glimmer"]
    removed = await http.delete(f"{base}/spells/{glimmer['id']}")
    assert glimmer["id"] not in [s["id"] for s in removed.json()["spells"]]


@pytest.mark.feature("FP-182")
async def test_a_spell_waiting_at_the_limit_blocks_turns_until_it_is_answered(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(make_app)
    equip_magic(app, cid, mana=20)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.rules = (s.rules or CampaignRules()).model_copy(
        update={"max_spells": 1, "forget_to_learn": True}
    )
    s.actors["player"].pending_spells = [
        Spell(
            id="glimmer",
            name="Glimmer",
            description="d",
            mana_usage=ManaUsage.LOW,
            effect_summary="e",
        )
    ]
    service.repo.save(cid, s, campaign.version)
    turn = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "I wait."}
    )
    assert turn.status_code == 409 and turn.json()["detail"].startswith("spell_swap")
    swapped = await http.post(
        f"{API}/campaigns/{cid}/player/spell-swap", json={"forget_spell_id": "frost"}
    )
    assert [x["id"] for x in swapped.json()["spells"]] == ["glimmer"]
    assert swapped.json()["pending_spells"] == []
