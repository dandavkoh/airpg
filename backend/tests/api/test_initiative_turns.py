"""Initiative in the turn API (docs/rules.md §14.1): who acts first, ambushes both ways,
opportunity attacks, readied actions, rule-made attacks and the time a fight takes. Dexterity
and wisdom are set far apart so no d20 decides the order or the surprise."""

from typing import Any

import pytest
from fastapi import FastAPI

from app.ai.gateway import AITimeout
from app.application.campaign_service import CampaignService
from app.application.combat_round import begin
from app.domain.rules.campaign import CampaignRules
from tests import scripts
from tests.api.test_combat_turns import attack, hostile, npc_plan, npc_prose
from tests.api.test_turns import MakeApp, play, started, state

pytestmark = [pytest.mark.anyio, pytest.mark.feature("FP-097")]

DULL = 1  # wisdom: passive perception 0, every stealth roll meets it


def edit(app: FastAPI, cid: str, actor_id: str, **attributes: int) -> None:
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    actor = s.actors[actor_id]
    actor.attributes = actor.attributes | attributes
    service.repo.save(cid, s, campaign.version)


def fighting(app: FastAPI, cid: str) -> None:
    """Starts a fight with the hostile characters here (the order is rolled)."""
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s, _ = begin(s, CampaignRules(), s.actors[s.player_id].location_id or "")
    service.repo.save(cid, s, campaign.version)


def act(**fields: Any) -> str:
    return scripts.dumps({"reason": "A fight.", "type": "plausible", "minutes": 5} | fields)


async def test_faster_enemies_act_before_the_players_first_attack(make_app: MakeApp) -> None:
    """The player's attack starts the fight; the faster wolf takes its turn first and the
    action waits (outpaced: no narration, no extraction, the client offers it again)."""
    app, http, cid, fake = await started(
        make_app,
        {"intent": [act(attacks=[attack("player", "grey-wolf")])]},
        npc_plan(("grey-wolf", attack("grey-wolf", "player"))),
        npc_prose("The wolf is quicker."),
    )
    hostile(app, cid, "Grey Wolf", faster=True)
    turn, events = await play(http, cid, "I strike the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert turn["outpaced"] is True and turn["attacks"] == []
    assert [c["actor_id"] for c in turn["initiative"]["order"]] == ["grey-wolf", "player"]
    assert [a["attacker_id"] for a in turn["npc_turns"]["attacks"]] == ["grey-wolf"]
    assert [c["purpose"] for c in turn["ai_calls"]] == ["intent", "npc_turns", "npc_narration"]
    assert "initiative" in [e for e, _ in events]
    after = state(app, cid)
    assert after.combat is not None and after.combat.round == 1  # now it is the player's turn
    assert all(h.kind != "player-action" for h in after.history[-2:])
    fake.assert_consumed()


async def test_a_faster_player_strikes_first_and_the_enemy_answers(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("You strike.", act(attacks=[attack("player", "grey-wolf")])),
        npc_plan(("grey-wolf", attack("grey-wolf", "player"))),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "I strike the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert not turn["outpaced"]
    assert [c["actor_id"] for c in turn["initiative"]["order"]] == ["player", "grey-wolf"]
    assert [a["attacker_id"] for a in turn["attacks"]] == ["player"]
    assert turn["attacks"][0]["edge"] is None and len(turn["attacks"][0]["dice"]) == 1
    if state(app, cid).actors["grey-wolf"].health > 0:
        assert [a["attacker_id"] for a in turn["npc_turns"]["attacks"]] == ["grey-wolf"]
    assert len(turn["ai_calls"]) <= 6
    fake.assert_consumed()


async def test_an_ambush_by_the_player_surprises_and_strikes_with_advantage(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "You leap at the wolf.", act(attacks=[attack("player", "grey-wolf")], ambush=True)
        ),
        npc_plan(("grey-wolf", attack("grey-wolf", "player"))),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    edit(app, cid, "grey-wolf", wisdom=DULL)
    turn, _ = await play(http, cid, "I leap at the wolf from the bushes.")
    assert turn["status"] == "completed", turn["error"]
    sprung = turn["initiative"]["ambush"]
    assert sprung["by_player"] is True
    assert [(n["actor_id"], n["surprised"]) for n in sprung["notices"]] == [("grey-wolf", True)]
    (blow,) = turn["attacks"]
    assert blow["edge"] == "advantage" and len(blow["dice"]) == 2
    assert blow["result"]["die"] == max(blow["dice"])
    npc = turn["npc_turns"]
    assert npc is None or not npc["attacks"]  # the surprised wolf loses its first turn


async def test_hidden_enemies_spring_an_ambush_on_the_player(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("All is quiet.", scripts.intent()),
        npc_plan(("grey-wolf", attack("grey-wolf", "player"))),
        npc_prose("Fangs from the dark!"),
    )
    hostile(app, cid, "Grey Wolf", faster=True)
    edit(app, cid, "player", wisdom=DULL)
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["grey-wolf"].hidden_from_player = True
    service.repo.save(cid, s, campaign.version)
    turn, _ = await play(http, cid, "I rest by the well.")
    assert turn["status"] == "completed", turn["error"]
    sprung = turn["initiative"]["ambush"]
    assert sprung["by_player"] is False
    assert ("player", True) in [(n["actor_id"], n["surprised"]) for n in sprung["notices"]]
    first = turn["npc_turns"]["attacks"][0]
    assert first["attacker_id"] == "grey-wolf" and first["edge"] == "advantage"
    kinds = [(t["actor_id"], t["kind"]) for t in turn["npc_turns"]["turns"]]
    assert ("player", "surprised") in kinds
    assert state(app, cid).in_combat


@pytest.mark.parametrize("disengage", [False, True])
async def test_leaving_a_fight_provokes_opportunity_attacks_unless_disengaging(
    make_app: MakeApp, disengage: bool
) -> None:
    travel = {"destination_id": "old-mill", "companions": []}
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You run.", act(travel=travel, disengage=disengage, minutes=0)),
        {"generation": [scripts.dumps(scripts.details("Mill Keeper"))]},
    )
    hostile(app, cid, "Grey Wolf")
    fighting(app, cid)
    turn, _ = await play(http, cid, "I run for the mill.")
    assert turn["status"] == "completed", turn["error"]
    struck = [a["attacker_id"] for a in turn["opportunity_attacks"]]
    assert struck == ([] if disengage else ["grey-wolf"])
    after = state(app, cid)
    if after.actors["player"].health > 0:
        assert after.actors["player"].location_id == "old-mill"
        assert not after.in_combat and after.combat is None  # nobody hostile at the mill


async def test_a_readied_attack_goes_off_before_the_trigger_acts(make_app: MakeApp) -> None:
    charge = {
        "actor_id": "grey-wolf",
        "action": "Charges.",
        "attack": attack("grey-wolf", "player"),
    }
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "You wait, spear lowered.",
            act(attacks=[attack("player", "grey-wolf")], ready="when the wolf charges"),
        ),
        {"npc_turns": [scripts.dumps({"actions": [charge], "readied_trigger": "grey-wolf"})]},
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    fighting(app, cid)
    turn, _ = await play(http, cid, "I hold my spear until the wolf charges.")
    assert turn["status"] == "completed", turn["error"]
    assert turn["attacks"] == [] and turn["readied"]["trigger"] == "when the wolf charges"
    (held,) = turn["npc_turns"]["readied_attacks"]
    assert held["attacker_id"] == "player" and held["target_id"] == "grey-wolf"
    combat = state(app, cid).combat
    assert combat is None or combat.readied is None  # spent


async def test_enemies_attack_by_the_rules_when_the_plan_fails(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You brace.", scripts.intent(minutes=0)),
        {"npc_turns": [AITimeout("fake")]},
        npc_prose("The wolf bites."),
    )
    hostile(app, cid, "Grey Wolf")
    fighting(app, cid)
    turn, _ = await play(http, cid, "I brace.")
    assert turn["status"] == "completed", turn["error"]
    npc = turn["npc_turns"]
    assert npc["rule_attacks"] == ["grey-wolf"]
    assert [a["attacker_id"] for a in npc["attacks"]] == ["grey-wolf"]


async def test_a_fight_takes_its_rounds_as_game_time(make_app: MakeApp) -> None:
    """In a fight the action's minutes do not pass; when it ends, 6 s per round do (1 min)."""
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "The wolf falls.",
            scripts.intent(minutes=5),
            scripts.changes({"type": "condition", "actor_id": "grey-wolf", "outcome": "dead"}),
        ),
    )
    hostile(app, cid, "Grey Wolf")
    fighting(app, cid)
    before = state(app, cid).time.total_minutes
    turn, _ = await play(http, cid, "I finish the wolf.")
    assert turn["status"] == "completed", turn["error"]
    after = state(app, cid)
    assert not after.in_combat and after.combat is None
    assert after.time.total_minutes - before == 1


async def test_a_faster_companion_does_not_hold_back_the_players_attack(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You strike.", act(attacks=[attack("player", "grey-wolf")])),
        npc_plan(("grey-wolf", None)),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["player"].party_member_ids = ["hedda-brook"]
    s.actors["player"].attributes["dexterity"] = 40  # +15 beats the wolf's best, 20 - 5
    s.actors["hedda-brook"].attributes["dexterity"] = 100
    service.repo.save(cid, s, campaign.version)
    turn, _ = await play(http, cid, "I strike the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert turn["initiative"]["order"][0]["actor_id"] == "hedda-brook"
    assert not turn["outpaced"] and [a["attacker_id"] for a in turn["attacks"]] == ["player"]
    acted = [(t["actor_id"], t["round"]) for t in turn["npc_turns"]["turns"]]
    assert acted[0] == ("hedda-brook", 1)  # her turn ahead of the player comes after the action


async def test_the_initiative_record_does_not_reveal_hidden_characters(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You strike.", act(attacks=[attack("player", "grey-wolf")])),
        npc_plan(),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf", "Shadow Cat")
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    s.actors["shadow-cat"].hidden_from_player = True
    service.repo.save(cid, s, campaign.version)
    turn, _ = await play(http, cid, "I strike the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert [c["actor_id"] for c in turn["initiative"]["order"]] == ["player", "grey-wolf"]
    assert state(app, cid).combat is not None and state(app, cid).combat.get("shadow-cat")
