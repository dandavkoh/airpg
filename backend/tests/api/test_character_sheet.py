"""Character sheet view (FP-141, FP-031, FP-042, FP-043): every value derived on the server."""

import pytest

from app.application.campaign_service import CampaignService
from app.domain.characters.actor import max_health
from app.domain.characters.dispositions import label
from app.domain.characters.spells import Spell, spell_cost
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


@pytest.mark.feature("FP-142")
@pytest.mark.feature("FP-141")
async def test_every_visible_character_has_a_sheet_like_the_player(make_app: MakeApp) -> None:
    """S28 (NPC view): the same derived values as the player's sheet; hidden ones stay hidden."""
    app, http, cid, _ = await started(make_app)
    response = await http.get(f"{API}/campaigns/{cid}/actors/hedda-brook/sheet")
    assert response.status_code == 200, response.text
    sheet = response.json()
    s = state(app, cid)
    hedda = s.actors["hedda-brook"]
    assert sheet["player"]["id"] == "hedda-brook"
    assert sheet["max_health"] == max_health(
        hedda, CampaignRules().character, external_modifiers(s, hedda)
    )
    assert {line["id"] for line in sheet["attributes"]} == set(hedda.attributes)
    assert (await http.get(f"{API}/campaigns/{cid}/player/sheet")).json()["feelings"] == []

    service: CampaignService = app.state.campaigns
    campaign, raw = service.repo.load(cid)
    raw.actors["hedda-brook"].dispositions = {"player": {"platonic": 60}}
    service.repo.save(cid, raw, campaign.version)
    feelings = (await http.get(f"{API}/campaigns/{cid}/actors/hedda-brook/sheet")).json()[
        "feelings"
    ]
    platonic = next(f for f in feelings if f["kind"] == "platonic")
    assert platonic == {
        "kind": "platonic",
        "value": 60,
        "min": -200,
        "max": 200,
        "label": label("platonic", 60),
    }

    campaign, raw = service.repo.load(cid)
    raw.actors["hedda-brook"].hidden_from_player = True
    service.repo.save(cid, raw, campaign.version)
    hidden = await http.get(f"{API}/campaigns/{cid}/actors/hedda-brook/sheet")
    assert hidden.status_code == 404
    assert (await http.get(f"{API}/campaigns/{cid}/actors/nobody/sheet")).status_code == 404


@pytest.mark.feature("FP-144")
@pytest.mark.feature("FP-046")
async def test_the_players_standings_name_the_reached_reputation_tier(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    url = f"{API}/campaigns/{cid}"
    faction = (await http.get(f"{url}/factions")).json()[0]
    faction["reputation_tiers"] = [
        {"threshold": -50, "label": "Distrusted"},
        {"threshold": 0, "label": "Known"},
        {"threshold": 40, "label": "Trusted"},
    ]
    assert (await http.put(f"{url}/factions/{faction['id']}", json=faction)).status_code == 200
    put = await http.put(f"{url}/player/factions/{faction['id']}/standing", json={"value": 45})
    assert put.status_code == 200, put.text

    standings = (await http.get(f"{url}/player/standings")).json()

    mine = next(s for s in standings if s["faction_id"] == faction["id"])
    assert mine == {"faction_id": faction["id"], "value": 45, "tier": "Trusted"}
    assert len(standings) == len((await http.get(f"{url}/factions")).json())


@pytest.mark.feature("FP-182")
@pytest.mark.feature("FP-181")
async def test_the_sheet_names_each_spells_cost_whether_mana_suffices_and_the_implant_capacity(
    make_app: MakeApp,
) -> None:
    """S33: the cost formula and the mana check stay on the server; the UI only shows them."""
    app, http, cid, _ = await started(make_app)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    player = s.actors["player"]
    player.spells = [
        Spell(
            id="spark",
            name="Spark",
            description="A spark.",
            mana_usage="low",
            effect_summary="Light.",
        ),
        Spell(
            id="storm",
            name="Storm",
            description="A storm.",
            mana_usage="high",
            effect_summary="Rain.",
        ),
    ]
    player.need_bars["mana"] = 30
    service.repo.save(cid, s, campaign.version)

    sheet = (await http.get(f"{API}/campaigns/{cid}/player/sheet")).json()

    rules = CampaignRules()
    assert [
        (line["spell"]["id"], line["cost"], line["affordable"]) for line in sheet["spells"]
    ] == [
        ("spark", spell_cost(player.spells[0], rules.spells, player.level), True),
        ("storm", spell_cost(player.spells[1], rules.spells, player.level), False),
    ]
    assert sheet["implant_capacity"] == rules.implant_capacity
