"""Prefixes, turn gates, action suggestions and ability selection (FP-006, FP-007, FP-009,
FP-015, FP-020, FP-034, FP-033) with the legacy scenarios PROG-2..PROG-8 (`scenarios/
progression/`) and ALT-1/ALT-2 (`scenarios/alternative-prompts/`)."""

from typing import Any

import pytest
from fastapi import FastAPI

from app.application.campaign_service import CampaignService
from app.domain.characters.actor import Ability
from app.domain.rules.campaign import CampaignRules
from tests import scripts
from tests.api.test_turns import API, MakeApp, play, started, state, without_history

pytestmark = pytest.mark.anyio


def level_up(app: FastAPI, cid: str, level: int = 2, extra: list[Ability] | None = None) -> None:
    service: CampaignService = app.state.campaigns
    campaign, s = service.repo.load(cid)
    player = s.actors["player"]
    player.level = level
    player.abilities += extra or []
    service.repo.save(cid, s, campaign.version)


def options(*names: str) -> dict[str, list[str]]:
    cards = [{"name": n, "description": f"{n}.", "type": "Passive"} for n in names]
    return {"abilities": [scripts.dumps({"abilities": cards})]}


SIX = ("Iron Lungs", "Night Eyes", "Steady Hands", "Wolf Tongue", "Long Stride", "Calm Mind")


# --- prefixes (FP-006, FP-009, FP-007) ------------------------------------------------------


@pytest.mark.feature("FP-006")
async def test_a_comment_needs_no_ai_call_and_changes_only_the_history(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(make_app)
    before = state(app, cid)
    turn, _ = await play(http, cid, "# remember to check the mill later")
    assert turn["status"] == "completed" and turn["ai_calls"] == []
    after = state(app, cid)
    assert without_history(after) == without_history(before)
    assert (after.history[-1].kind, after.history[-1].content) == (
        "comment",
        "# remember to check the mill later",
    )


@pytest.mark.feature("FP-009")
async def test_alt1_a_question_is_answered_without_touching_the_game(make_app: MakeApp) -> None:
    app, http, cid, fake = await started(
        make_app, {"narration": ["The mill belongs to the Wardens."]}
    )
    before = state(app, cid)
    turn, _ = await play(http, cid, "? Who owns the mill?")
    assert turn["narration"] == "The mill belongs to the Wardens."
    assert [c["purpose"] for c in turn["ai_calls"]] == ["narration"]
    after = state(app, cid)
    assert without_history(after) == without_history(before)  # no time, no events
    assert [h.kind for h in after.history[-2:]] == ["question", "question-answer"]
    assert "<question>\nWho owns the mill?\n</question>" in fake.requests[-1].messages[0].content


@pytest.mark.feature("FP-007")
async def test_alt2_creative_mode_needs_the_game_master_and_still_validates(
    make_app: MakeApp,
) -> None:
    app, http, cid, _ = await started(make_app)
    refused = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "! A dragon lands."}
    )
    assert refused.status_code == 403 and refused.json()["code"] == "game_master_mode_required"
    app2, http2, cid2, fake = await started(
        make_app,
        {
            "narration": ["A dragon lands on the green."],
            "extraction": [
                scripts.changes(
                    {"type": "npc_appear", "name": "Old Red", "is_hostile": True},
                    {"type": "currency", "amount": 999_999},  # still bounded
                )
            ],
        },
    )
    app2.state.campaigns.rules = CampaignRules(game_master_mode=True)
    turn, _ = await play(http2, cid2, "! A dragon lands.")
    assert [c["purpose"] for c in turn["ai_calls"]][:2] == ["narration", "extraction"]
    assert [a["change"]["type"] for a in turn["applied"]] == ["npc_appear", "time_passed"]
    assert [r["code"] for r in turn["rejected"]] == ["out_of_range"]
    narration = [r for r in fake.requests if r.purpose == "narration"][-1]
    assert "authoritative creative-mode action" in narration.messages[0].content


# --- gates (FP-020) ---------------------------------------------------------------------------


@pytest.mark.feature("FP-020")
async def test_prog2_a_pending_selection_blocks_turns_and_moves_before_any_change(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await started(make_app)
    level_up(app, cid)
    before = state(app, cid)
    turn = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t1", "text": "I wait."}
    )
    assert turn.status_code == 409 and turn.json()["code"] == "pending_choice"
    exit_id = next(e for e in before.exits.values() if e.from_location_id == "village-green").id
    moved = await http.post(f"{API}/campaigns/{cid}/move", json={"exit_id": exit_id})
    assert moved.status_code == 409 and moved.json()["code"] == "pending_choice"
    assert state(app, cid) == before and fake.requests[-1].purpose != "intent"
    comment, _ = await play(http, cid, "# thinking about it")  # comments stay allowed
    assert comment["status"] == "completed"


@pytest.mark.feature("FP-020")
async def test_open_quest_offers_block_turns(make_app: MakeApp) -> None:
    offer = {"type": "quest_received", "name": "Mend the Fence", "objectives": ["Fix it"]}
    app, http, cid, _ = await started(
        make_app, scripts.turn("Hedda asks for help.", scripts.intent(), scripts.changes(offer))
    )
    await play(http, cid, "I talk to Hedda.", "t1")
    blocked = await http.post(
        f"{API}/campaigns/{cid}/turns", json={"client_turn_id": "t2", "text": "I wait."}
    )
    assert blocked.status_code == 409 and "quest_offer" in blocked.json()["detail"]


# --- ability selection (FP-034) ---------------------------------------------------------------


async def _pending(make_app: MakeApp, *answers: dict[str, list[str]], **kw: Any) -> Any:
    app, http, cid, fake = await started(make_app, *answers)
    level_up(app, cid, **kw)
    return app, http, cid, fake


@pytest.mark.feature("FP-034")
async def test_prog3_prog4_options_exclude_known_names_and_a_submit_clears_the_gate(
    make_app: MakeApp,
) -> None:
    app, http, cid, fake = await _pending(make_app, options("Trail Sense", *SIX[:5]), options(*SIX))
    base = f"{API}/campaigns/{cid}/player/ability-selection"
    pending = (await http.get(base)).json()
    assert (pending["level"], pending["options_ready"], pending["options"]) == (2, False, [])
    generated = (await http.post(f"{base}/options")).json()
    assert [o["name"] for o in generated["options"]] == list(SIX)
    assert "'Trail Sense' is already known" in fake.requests[-1].messages[-1].content  # repaired
    again = await http.post(f"{base}/options")  # stored, no second call
    assert again.json()["options"] == generated["options"]
    chosen = await http.post(
        base, json={"level": 2, "selected": list(SIX[:3]), "declined": [SIX[0], SIX[3]]}
    )
    assert chosen.status_code == 200, chosen.text
    player = chosen.json()
    names = [a["name"] for a in player["abilities"]]
    assert len(names) == 6 and set(SIX[:3]) <= set(names)  # 3 per level, no level of their own
    assert set(player["declined_abilities"]) == set(SIX[3:])  # only unselected ones (PROG-4)
    assert (await http.get(base)).json() is None
    fake.assert_consumed()


@pytest.mark.feature("FP-034")
@pytest.mark.parametrize(
    ("choice", "code"),
    [
        ({"level": 3, "selected": list(SIX[:3])}, "wrong_level"),
        ({"level": 2, "selected": list(SIX[:2])}, "wrong_count"),
        ({"level": 2, "selected": list(SIX[:4])}, "wrong_count"),
        ({"level": 2, "selected": [SIX[0], SIX[0], SIX[1]]}, "duplicate"),
        ({"level": 2, "selected": [SIX[0], SIX[1], "Flight"]}, "unknown_option"),
        ({"level": 2, "selected": list(SIX[:3]), "declined": [SIX[4], SIX[4]]}, "duplicate"),
    ],
)
async def test_prog5_invalid_submissions_change_nothing(
    make_app: MakeApp, choice: dict[str, Any], code: str
) -> None:
    app, http, cid, _ = await _pending(make_app, options(*SIX))
    base = f"{API}/campaigns/{cid}/player/ability-selection"
    await http.post(f"{base}/options")
    before = state(app, cid)
    response = await http.post(base, json=choice)
    assert response.status_code == 422 and code in response.json()["detail"]
    assert state(app, cid) == before


@pytest.mark.feature("FP-034")
async def test_an_ability_gained_in_between_counts_and_only_the_rest_is_chosen(
    make_app: MakeApp,
) -> None:
    kept = Ability(name="Old Habit", description="Hard to break.")
    app, http, cid, _ = await _pending(make_app, options(*SIX), extra=[kept])
    base = f"{API}/campaigns/{cid}/player/ability-selection"
    generated = (await http.post(f"{base}/options")).json()
    assert (generated["required"], len(generated["options"])) == (2, 6)
    too_many = await http.post(base, json={"level": 2, "selected": list(SIX[:3])})
    assert too_many.status_code == 422 and "wrong_count" in too_many.json()["detail"]
    player = (await http.post(base, json={"level": 2, "selected": list(SIX[:2])})).json()
    assert "Old Habit" in [a["name"] for a in player["abilities"]]
    assert (await http.get(base)).json() is None


@pytest.mark.feature("FP-034")
async def test_prog7_several_missing_levels_are_chosen_lowest_first(make_app: MakeApp) -> None:
    app, http, cid, _ = await _pending(
        make_app, options(*SIX), options(*(n + " II" for n in SIX)), level=3
    )
    base = f"{API}/campaigns/{cid}/player/ability-selection"
    await http.post(f"{base}/options")
    await http.post(base, json={"level": 2, "selected": list(SIX[:3])})
    still = (await http.get(base)).json()
    assert still["level"] == 3  # play stays gated between selections
    await http.post(f"{base}/options")
    await http.post(base, json={"level": 3, "selected": [n + " II" for n in SIX[:3]]})
    assert (await http.get(base)).json() is None


@pytest.mark.feature("FP-034")
async def test_a_known_ability_can_be_edited(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    base = f"{API}/campaigns/{cid}/player/abilities"
    known = state(app, cid).actors["player"].abilities[0]
    changed = {
        "name": "Lantern Eyes",
        "description": "Sees in the dark like a cat.",
        "short_description": "Sees in the dark.",
        "type": "Passive",
    }
    edited = await http.put(base, json={"name": known.name, "ability": changed})
    assert edited.status_code == 200, edited.text
    names = [a["name"] for a in edited.json()["abilities"]]
    assert "Lantern Eyes" in names and known.name not in names
    assert state(app, cid).actors["player"].abilities[0].model_dump() == changed

    before = state(app, cid)
    unknown = await http.put(base, json={"name": "Flight", "ability": changed | {"name": "Wings"}})
    other = before.actors["player"].abilities[1].name
    clash = await http.put(
        base, json={"name": "Lantern Eyes", "ability": changed | {"name": other}}
    )
    empty = await http.put(base, json={"name": "Lantern Eyes", "ability": changed | {"name": ""}})
    assert (unknown.status_code, clash.status_code, empty.status_code) == (422, 422, 422)
    assert "unknown_ability" in unknown.json()["detail"] and "duplicate" in clash.json()["detail"]
    assert state(app, cid) == before


@pytest.mark.feature("FP-033")
async def test_prog8_spending_a_skill_point(make_app: MakeApp) -> None:
    app, http, cid, _ = await started(make_app)
    base = f"{API}/campaigns/{cid}/player/skills"
    before = state(app, cid).actors["player"].skills["stealth"]
    spent = await http.post(f"{base}/stealth/increase")
    assert spent.status_code == 200 and spent.json()["skills"]["stealth"] == before + 1
    unknown = await http.post(f"{base}/ghost-skill/increase")
    assert unknown.status_code == 422
    for _ in range(40):  # the pool runs out (point pools, FP-033)
        last = await http.post(f"{base}/stealth/increase")
        if last.status_code == 422:
            break
    assert last.status_code == 422
    points = (await http.get(f"{API}/campaigns/{cid}/actors/player/points")).json()
    assert points["skill_remaining"] == 0  # what the sheet shows (FP-141, FP-159)


@pytest.mark.feature("FP-033")
async def test_free_points_are_derived_by_the_server(make_app: MakeApp) -> None:
    """B8: the client shows free points without formulas of its own (legacy point totals in
    the player stats page and the NPC view, `npc_view_point_totals`)."""
    app, http, cid, _ = await started(make_app)
    url = f"{API}/campaigns/{cid}/actors"
    player = (await http.get(f"{url}/player/points")).json()
    assert set(player) >= {"attribute_remaining", "skill_remaining", "max_skill"}
    await http.post(f"{API}/campaigns/{cid}/player/skills/stealth/increase")
    after = (await http.get(f"{url}/player/points")).json()
    assert after["skill_remaining"] == player["skill_remaining"] - 1
    assert (await http.get(f"{url}/hedda-brook/points")).status_code == 200
    assert (await http.get(f"{url}/nobody/points")).status_code == 404


# --- suggestions (FP-015) ------------------------------------------------------------------------


@pytest.mark.feature("FP-015")
async def test_exactly_three_suggestions_and_nothing_changes(make_app: MakeApp) -> None:
    three = scripts.dumps({"actions": ["I wave.", "I look at the mill.", "I sit down."]})
    two = scripts.dumps({"actions": ["I wave.", "I sit."]})
    app, http, cid, fake = await started(make_app, {"suggestions": [two, three]})
    before = state(app, cid)
    response = await http.post(f"{API}/campaigns/{cid}/action-suggestions")
    assert response.json() == {"actions": ["I wave.", "I look at the mill.", "I sit down."]}
    assert state(app, cid) == before
