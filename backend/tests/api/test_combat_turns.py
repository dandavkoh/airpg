"""Combat and NPC turns (FP-095, FP-096, FP-097, BUG-14) with the legacy scenarios
COMBAT-1..3 (`legacy/tests/followup_api_playtest/scenarios/combat/`), adapted to the turn API:
attacks come from the intent, NPC turns follow the action."""

from typing import Any

import pytest
from fastapi import FastAPI

from app.ai.budget import Budget
from app.application.campaign_service import CampaignService
from app.domain.characters.actor import new_actor
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spells import ManaUsage, Spell, spell_cost
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from tests import scripts
from tests.api.test_turns import MakeApp, merge, play, started, state

pytestmark = pytest.mark.anyio


QUICK, SLOW = 60, 1  # dexterity: +25 and -5 on initiative, so the order never depends on the d20


def hostile(app: FastAPI, cid: str, *names: str, faster: bool = False) -> None:
    """Puts hostile NPCs into the scene and gives the player a fire bomb. The player wins the
    initiative unless the enemies are `faster`."""
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    here = s.actors[s.player_id].location_id
    for name in names:
        npc = new_actor(
            CampaignRules().character,
            SkillRegistry(skills=s.skills),
            id=name.lower().replace(" ", "-"),
            name=name,
            is_npc=True,
        )
        npc.is_hostile, npc.location_id = True, here
        npc.attributes["dexterity"] = QUICK if faster else SLOW
        s.actors[npc.id] = npc
    s.actors[s.player_id].attributes["dexterity"] = SLOW if faster else QUICK
    s.things["fire-bomb"] = Thing(id="fire-bomb", name="Fire Bomb", rarity="Common", level=1)
    s.actors[s.player_id].inventory["fire-bomb"] = 1
    service.repo.save(cid, s, campaign.version)


def attack(attacker: str, *targets: str, area: bool = False, **target: Any) -> dict[str, Any]:
    return {
        "attacker_id": attacker,
        "targets": [{"target_id": t} | target.get(t, {}) for t in targets],
        "weapon_id": "fire-bomb" if area else None,
        "attack_skill": "Melee Combat",
        "damage_attribute": "strength",
        "area": area,
    }


def intent(*attacks: dict[str, Any], minutes: int = 0) -> str:
    return scripts.dumps(
        {"reason": "A fight.", "type": "plausible", "minutes": minutes, "attacks": list(attacks)}
    )


def npc_plan(*actions: tuple[str, dict[str, Any] | None]) -> dict[str, list[str]]:
    plan = [{"actor_id": a, "action": "Acts.", "attack": att} for a, att in actions]
    return {"npc_turns": [scripts.dumps({"actions": plan})]}


def npc_prose(text: str = "The fight goes on.", *changes: dict[str, Any]) -> dict[str, list[str]]:
    return {"npc_narration": [scripts.dumps({"prose": text, "changes": list(changes)})]}


@pytest.mark.feature("FP-096")
@pytest.mark.feature("FP-097")
async def test_combat1_a_hostile_npc_attacks_once_and_is_not_scheduled_twice(
    make_app: MakeApp,
) -> None:
    """COMBAT-1: the player braces; combat starts; the wolf's attack resolves exactly once
    although the plan names the wolf twice."""
    bite = attack("grey-wolf", "player")
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "You raise your staff.",
            scripts.intent(),
            scripts.changes({"type": "combat", "state": "started"}),
        ),
        npc_plan(("grey-wolf", bite), ("grey-wolf", bite)),
        npc_prose("The wolf lunges."),
    )
    hostile(app, cid, "Grey Wolf")
    before = state(app, cid).actors["player"].health
    turn, events = await play(http, cid, "I brace for the wolf.")
    assert turn["status"] == "completed", turn["error"]
    npc = turn["npc_turns"]
    assert [a["actor_id"] for a in npc["actions"]] == ["grey-wolf"]
    assert npc["notes"] == ["'grey-wolf' cannot act now"]
    (outcome,) = npc["attacks"]
    after = state(app, cid)
    assert after.actors["player"].health == before - outcome["result"]["damage"]
    assert after.in_combat  # the wolf is still standing
    assert [e for e, _ in events].count("attack") == 1
    assert after.history[-1].kind == "npc-turn" and after.history[-1].content == "The wolf lunges."
    assert npc["entry_id"] == after.history[-1].id  # the story log finds the attacks by it (S50)
    fake.assert_consumed()


@pytest.mark.feature("FP-095")
@pytest.mark.feature("FP-096")
async def test_combat2_a_companion_attacking_starts_the_fight_and_acts_in_its_own_slot(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await started(
        make_app,
        scripts.turn("Hedda swings her pitchfork.", intent(attack("hedda-brook", "grey-wolf"))),
        npc_plan(("hedda-brook", None), ("grey-wolf", attack("grey-wolf", "hedda-brook"))),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "Hedda and I fight the wolf.")
    assert turn["attacks"] == []  # §14.1: the companion attacks on its own turn
    assert turn["notes"] == ["'hedda-brook' attacks on its own turn"]
    assert {c["actor_id"] for c in turn["initiative"]["order"]} == {
        "player",
        "hedda-brook",
        "grey-wolf",
    }
    assert [a["attacker_id"] for a in turn["npc_turns"]["attacks"]] == ["grey-wolf"]
    fake.assert_consumed()


@pytest.mark.feature("FP-095")
async def test_combat3_an_area_attack_shares_one_roll_across_distinct_targets(
    make_app: MakeApp,
) -> None:
    """COMBAT-3: one fire bomb, one die for both rats, distinct effectiveness and position,
    exact health, the bomb is used up (reported by the extraction)."""
    bomb = attack(
        "player",
        "giant-rat",
        "sewer-rat",
        area=True,
        **{"giant-rat": {"effectiveness": 4}, "sewer-rat": {"position": "edge"}},
    )
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "The bomb bursts.",
            intent(bomb),
            scripts.changes({"type": "consume", "thing_id": "fire-bomb"}),
        ),
        npc_plan(),
        npc_prose(),
    )
    hostile(app, cid, "Giant Rat", "Sewer Rat")
    before = state(app, cid)
    turn, _ = await play(http, cid, "I throw the fire bomb at the rats.")
    giant, sewer = turn["attacks"]
    assert (giant["target_id"], sewer["target_id"]) == ("giant-rat", "sewer-rat")
    assert giant["result"]["die"] == sewer["result"]["die"]  # one shared roll
    assert sewer["result"]["hit_total"] == giant["result"]["hit_total"] - 4  # edge: +4 defense
    after = state(app, cid)
    for a in (giant, sewer):
        target = a["target_id"]
        assert after.actors[target].health == before.actors[target].health - a["result"]["damage"]
    assert "fire-bomb" not in after.things
    assert turn["initiative"]["order"][0]["actor_id"] == "player"  # the player was faster


@pytest.mark.feature("FP-095")
async def test_invalid_attacks_are_dropped_with_a_note(make_app: MakeApp) -> None:
    twice = attack("player", "grey-wolf", "grey-wolf", area=True)
    single_multi = attack("player", "grey-wolf", "hedda-brook")
    app, http, cid, _ = await started(
        make_app,
        scripts.turn("You flail.", intent(twice, single_multi, attack("player", "nobody"))),
        npc_plan(),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "I attack everyone.")
    assert turn["attacks"] == []
    assert [n.split(": ")[1] for n in turn["notes"]] == [
        "each target only once",
        "several targets need an area attack",
        "target 'nobody' is not here",
    ]


@pytest.mark.feature("FP-097")
async def test_combat_ends_when_no_hostile_can_fight(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "The wolf falls.",
            scripts.intent(),
            scripts.changes(
                {"type": "combat", "state": "started"},
                {"type": "condition", "actor_id": "grey-wolf", "outcome": "dead"},
            ),
        ),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "I finish the wolf.")
    assert turn["npc_turns"] is None  # nobody hostile left and turns outside combat are off
    assert not state(app, cid).in_combat


@pytest.mark.feature("FP-037")
async def test_a_dead_player_cannot_play_on(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "Darkness.",
            scripts.intent(),
            scripts.changes({"type": "condition", "actor_id": "player", "outcome": "dead"}),
        ),
    )
    await play(http, cid, "I drink the strange potion.")
    assert state(app, cid).actors["player"].is_dead
    response = await http.post(
        f"/api/v1/campaigns/{cid}/turns", json={"client_turn_id": "t2", "text": "I wake up."}
    )
    assert response.status_code == 422 and "player_dead" in response.json()["detail"]


@pytest.mark.feature("FP-096")
@pytest.mark.feature("TI-10")
async def test_npc_turns_never_exceed_the_turn_budget(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(
        make_app,
        merge(
            scripts.turn(
                "Snarling.",
                scripts.intent(),
                scripts.changes({"type": "combat", "state": "started"}),
            ),
            npc_plan(("grey-wolf", None)),
        ),
        budget=Budget(max_calls_per_turn=4, background_enabled=False),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "I wait.")
    assert turn["status"] == "completed" and len(turn["ai_calls"]) == 4
    npc = turn["npc_turns"]  # the plan was made, its prose did not fit: the mechanics stand
    assert npc["prose"] == "" and npc["actions"][0]["actor_id"] == "grey-wolf"


@pytest.mark.feature("FP-096")
@pytest.mark.feature("FP-021")
async def test_prose_rewrites_never_take_the_calls_the_enemies_need(make_app: MakeApp) -> None:
    """Budget 6: intent, narration, extraction and the two NPC calls come first; the slop
    rewrite only gets the one call left (it used to take two and the wolf skipped its turn)."""
    sloppy = "The harmonic resonance hummed."
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            sloppy, scripts.intent(), scripts.changes({"type": "combat", "state": "started"})
        ),
        {"slop": [sloppy, sloppy]},  # rewrites that do not help
        npc_plan(("grey-wolf", attack("grey-wolf", "player"))),
        npc_prose("The wolf lunges."),
        budget=Budget(max_calls_per_turn=6, background_enabled=False),
    )
    hostile(app, cid, "Grey Wolf")
    turn, _ = await play(http, cid, "I brace for the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert turn["npc_turns"] and turn["npc_turns"]["attacks"], "the wolf acted"
    assert turn["slop"] is not None  # found and reported
    assert [c["purpose"] for c in turn["ai_calls"]].count("slop") == 1


@pytest.mark.feature("FP-095")
@pytest.mark.feature("FP-097")
async def test_the_scene_shows_the_combat_state_and_everyones_maximum_health(
    make_app: MakeApp,
) -> None:
    """S26 (combat UI): health bars need the maximum from the server, the client computes none."""
    app, http, cid, _ = await started(
        make_app,
        scripts.turn(
            "You raise your staff.",
            scripts.intent(),
            scripts.changes({"type": "combat", "state": "started"}),
        ),
        npc_plan(),
        npc_prose(),
    )
    hostile(app, cid, "Grey Wolf")
    before = (await http.get(f"/api/v1/campaigns/{cid}/scene")).json()
    assert before["in_combat"] is False
    rules = CampaignRules().character
    s = state(app, cid)
    shown = ["player", *(a["id"] for a in before["present"])]
    assert "grey-wolf" in shown
    assert before["max_health"] == {i: max_health_of(s, i, rules) for i in shown}
    turn, _ = await play(http, cid, "I brace for the wolf.")
    assert turn["status"] == "completed", turn["error"]
    assert (await http.get(f"/api/v1/campaigns/{cid}/scene")).json()["in_combat"] is True


def max_health_of(s: Any, actor_id: str, rules: Any) -> int:
    from app.domain.characters.actor import max_health
    from app.domain.modifiers import external_modifiers

    actor = s.actors[actor_id]
    return max_health(actor, rules, external_modifiers(s, actor))


def give_spell(app: FastAPI, cid: str, actor_id: str, mana: float) -> float:
    """Teaches the NPC a fire spell and sets its mana; returns what the spell costs."""
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    npc = s.actors[actor_id]
    npc.spells = [
        Spell(
            id="firebolt",
            name="Firebolt",
            description="A bolt of fire.",
            mana_usage=ManaUsage.MEDIUM,
            effect_summary="Burns one target.",
        )
    ]
    npc.need_bars["mana"] = mana
    service.repo.save(cid, s, campaign.version)
    return spell_cost(npc.spells[0], CampaignRules().spells, npc.level)


@pytest.mark.feature("FP-096")
@pytest.mark.feature("FP-182")
@pytest.mark.parametrize("enough", [True, False])
async def test_an_npc_casts_its_own_spell_with_its_mana(make_app: MakeApp, enough: bool) -> None:
    """The cost is paid from the caster's mana before its attack; without enough mana the
    spell fails, its attack is dropped and the narration is told so."""
    bolt = attack("grey-wolf", "player")
    plan = [{"actor_id": "grey-wolf", "action": "Casts.", "spell": "firebolt", "attack": bolt}]
    app, http, cid, fake = await started(
        make_app,
        scripts.turn(
            "You raise your staff.",
            scripts.intent(minutes=0),  # mana refills with time
            scripts.changes({"type": "combat", "state": "started"}),
        ),
        {"npc_turns": [scripts.dumps({"actions": plan})]},
        npc_prose("Fire flies."),
    )
    hostile(app, cid, "Grey Wolf")
    cost = give_spell(app, cid, "grey-wolf", 100 if enough else 1)
    turn, _ = await play(http, cid, "I wait.")
    assert turn["status"] == "completed", turn["error"]
    npc = turn["npc_turns"]
    assert npc["spells"]["grey-wolf"]["name"] == "Firebolt"
    assert npc["spells"]["grey-wolf"]["cast"] is enough
    mana = state(app, cid).actors["grey-wolf"].need_bars["mana"]
    assert mana == (100 - cost if enough else 1)
    assert bool(npc["attacks"]) is enough
    narration = fake.requests[-1].messages[-1].content
    assert ("Casts Firebolt: Burns one target." in narration) is enough
    assert ("the spell fails" in narration) is not enough
