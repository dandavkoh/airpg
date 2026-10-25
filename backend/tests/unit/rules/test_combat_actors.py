"""Attacks between actors and NPC-turn pruning (FP-095, FP-096, BUG-14)."""

import pytest

from app.ai.schemas.combat import NpcAction
from app.application.npc_turns import prune
from app.domain.combat import can_act, resolve
from app.domain.encounter import AttackSpec, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.rules.campaign import CampaignRules, NpcTurnRules
from app.domain.state import GameState
from tests.factories import small_state

RULES = CampaignRules()


def _state() -> GameState:
    state = small_state()
    for name in ("wolf", "rat"):
        state.actors[name] = state.actors["mira"].model_copy(
            update={
                "id": name,
                "name": name.title(),
                "is_hostile": True,
                "dispositions": {},
                "relationships": {},
                "faction_id": None,
            }
        )
    state.actors["hero"].party_member_ids = []
    return state


@pytest.mark.feature("BUG-14")
def test_bug14_hostile_npcs_act_up_to_their_own_limit() -> None:
    state = _state()
    actions = [NpcAction(actor_id=a, action="Acts.") for a in ("wolf", "rat", "mira")]
    allowed = {"wolf", "rat", "mira"}
    kept, notes = prune(state, actions, allowed, RULES.combat_npc_turns)
    assert [a.actor_id for a in kept] == ["wolf", "rat", "mira"]  # legacy: no hostile at all
    limited = NpcTurnRules(enabled=True, max_friendly=0, max_hostile=1, frequency=1)
    kept, notes = prune(state, actions, allowed, limited)
    assert [a.actor_id for a in kept] == ["wolf"]
    assert notes == ["'rat' exceeds the hostile limit", "'mira' exceeds the friendly limit"]


@pytest.mark.feature("FP-096")
def test_npc_turn_defaults_follow_the_legacy_config() -> None:
    assert (RULES.npc_turns.enabled, RULES.npc_turns.frequency) == (False, 0.3)
    assert (RULES.combat_npc_turns.enabled, RULES.combat_npc_turns.frequency) == (True, 1.0)
    # §14.1: with initiative every enemy takes its turn, so the hostile limit grew from 2
    assert (RULES.combat_npc_turns.max_hostile, RULES.combat_npc_turns.max_friendly) == (6, 2)


@pytest.mark.feature("FP-095")
def test_an_attack_is_reproducible_and_damage_becomes_a_health_command() -> None:
    spec = AttackSpec(
        attacker_id="hero",
        targets=[TargetSpec(target_id="wolf")],
        weapon_id="sword",
        attack_skill="Melee Combat",
        circumstances=[10],
    )
    first, again = _state(), _state()
    outcomes, commands = resolve(first, spec, RULES, "square")
    assert resolve(again, spec, RULES, "square")[0] == outcomes
    (outcome,) = outcomes
    assert outcome.circumstances_dropped  # +10 in one entry is out of bounds (BUG-05)
    assert outcome.result.hit and commands[0].delta == -outcome.result.damage  # type: ignore[union-attr]


@pytest.mark.feature("FP-095")
@pytest.mark.parametrize(
    ("spec", "code"),
    [
        (
            AttackSpec(
                attacker_id="hero", targets=[TargetSpec(target_id="wolf")], weapon_id="eye-x"
            ),
            "not_held",
        ),
        (
            AttackSpec(attacker_id="hero", targets=[TargetSpec(target_id="cellar-ghost")]),
            "not_present",
        ),
        (AttackSpec(attacker_id="wolf", targets=[TargetSpec(target_id="wolf")]), "invalid_action"),
        (AttackSpec(attacker_id="ghost", targets=[TargetSpec(target_id="wolf")]), "not_present"),
    ],
)
def test_invalid_attacks_raise_rule_violations(spec: AttackSpec, code: str) -> None:
    state = _state()
    state.actors["hero"].location_id = "square"
    with pytest.raises(RuleViolation) as caught:
        resolve(state, spec, RULES, "square")
    assert caught.value.code == code


@pytest.mark.feature("FP-095")
def test_the_dead_and_the_beaten_cannot_act() -> None:
    state = _state()
    wolf = state.actors["wolf"]
    assert can_act(wolf)
    wolf.health = 0
    assert not can_act(wolf)
    spec = AttackSpec(attacker_id="wolf", targets=[TargetSpec(target_id="hero")])
    with pytest.raises(RuleViolation, match="cannot attack"):
        resolve(state, spec, RULES, "square")
