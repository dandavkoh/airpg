"""Character sheet view (FP-141, FP-031, FP-042, FP-043): every value derived on the server."""

import pytest

from app.application.campaign_service import CampaignService
from app.domain.characters.actor import max_health
from app.domain.characters.status_effects import EffectModifier, StatusEffect
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from tests.api.test_turns import API, MakeApp, started, state

pytestmark = pytest.mark.anyio


@pytest.mark.feature("FP-141")
@pytest.mark.feature("FP-031")
@pytest.mark.feature("FP-043")
async def test_the_sheet_names_every_modifier_and_derives_every_value(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.things["walking-staff"].attribute_bonuses = {"strength": 2}
    blessing = StatusEffect(
        id="blessed",
        name="Blessed",
        description="A warm glow.",
        attributes=[EffectModifier(target="strength", amount=1)],
        skills=[EffectModifier(target="perception", amount=-1)],
    )
    s.actors["player"].status_effects.append(blessing)
    service.repo.save(cid, s, campaign.version)
    assert (
        await http.post(f"{API}/campaigns/{cid}/player/equip", json={"item_id": "walking-staff"})
    ).status_code == 200

    response = await http.get(f"{API}/campaigns/{cid}/player/sheet")

    assert response.status_code == 200
    sheet = response.json()
    after = state(app, cid)
    player = after.actors["player"]
    strength = next(a for a in sheet["attributes"] if a["id"] == "strength")
    assert strength["label"] == "Strength"
    assert strength["value"] == strength["base"] + 3
    assert sorted((m["source"], m["origin"], m["amount"]) for m in strength["modifiers"]) == [
        ("equipment", "Walking Staff", 2),
        ("status_effect", "Blessed", 1),
    ]
    perception = next(s for s in sheet["skills"] if s["id"] == "perception")
    assert perception["value"] == perception["base"] - 1
    assert sheet["max_health"] == max_health(
        player, CampaignRules().character, external_modifiers(after, player)
    )
    assert {n["id"] for n in sheet["needs"]} == set(player.need_bars)
    food = next(n for n in sheet["needs"] if n["id"] == "food")
    assert (food["min"], food["max"]) == (0, 1000) and food["state"] is not None
    assert len(sheet["gear"]) == 17
    assert next(g for g in sheet["gear"] if g["id"] == "right-hand")["item_id"] == "walking-staff"
    staff = next(i for i in sheet["inventory"] if i["thing"]["id"] == "walking-staff")
    assert staff["slots"] == ["right-hand"] and staff["thing"]["name"] == "Walking Staff"
    assert sheet["points"]["skill_remaining"] == service.points(cid, "player").skill_remaining


@pytest.mark.feature("FP-141")
async def test_the_sheet_of_an_unknown_campaign_is_404(make_app: MakeApp) -> None:
    _, http, _, _ = await started(make_app)
    assert (await http.get(f"{API}/campaigns/no-such/player/sheet")).status_code == 404
