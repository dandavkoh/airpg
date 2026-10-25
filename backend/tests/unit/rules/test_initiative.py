"""Initiative, turn order and surprise after D&D 5e (docs/rules.md §14.1)."""

import json

import pytest

from app.domain.commands import SetCombat, SetInitiative, apply
from app.domain.encounter import AttackSpec, Combat, Combatant, ReadiedAction, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.initiative import (
    ambush,
    attack_edge,
    begin_player_turn,
    can_react,
    combat_minutes,
    default_attack,
    fighters,
    join,
    lurkers,
    ordered,
    passive_perception,
    retarget,
    roll_initiative,
    start,
    turns_until_player,
    use_reaction,
    wielded_weapon,
)
from app.domain.items.thing import Thing
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.combat import CombatRules, Edge, InitiativeRules, roll_edge
from app.domain.rules.dice import Rng
from app.domain.state import GameState, invariant_violations
from app.persistence.migrations import migrate
from tests.factories import small_state

RULES = CampaignRules()


def _rules(**initiative: object) -> CampaignRules:
    return RULES.model_copy(
        update={"combat": CombatRules(initiative=InitiativeRules.model_validate(initiative))}
    )


def _fight() -> GameState:
    """Hero (party: Mira) against a hostile wolf and rat; a neutral merchant stands by."""
    state = small_state()
    base = state.actors["mira"]
    for name, hostile in (("wolf", True), ("rat", True), ("merchant", False)):
        state.actors[name] = base.model_copy(
            update={
                "id": name,
                "name": name.title(),
                "is_hostile": hostile,
                "dispositions": {},
                "relationships": {},
                "faction_id": None,
            }
        )
    return state


def _c(actor_id: str, initiative: int, **fields: object) -> Combatant:
    return Combatant.model_validate(
        {"actor_id": actor_id, "initiative": initiative, "dice": [10], "modifier": 0, "score": 10}
        | fields
    )


def _combat(*order: Combatant, round: int = 1) -> Combat:
    return Combat(round=round, order=list(order))


def test_roll_edge_keeps_the_higher_or_the_lower_of_two_dice() -> None:
    for edge, pick in ((Edge.ADVANTAGE, max), (Edge.DISADVANTAGE, min)):
        kept, dice = roll_edge(Rng.from_seed(7), edge)
        assert len(dice) == 2 and kept == pick(dice)
    assert roll_edge(Rng.from_seed(7), None, 13) == (13, [13])


def test_initiative_is_a_d20_plus_the_dexterity_modifier() -> None:
    state = _fight()
    hero = roll_initiative(state, RULES, "hero", die=15)
    # dexterity 12 + 1 from the "Warmed" effect = 13 -> +1
    assert (hero.dice, hero.modifier, hero.initiative, hero.score) == ([15], 1, 16, 13)
    assert hero.edge is None and not hero.surprised
    other = roll_initiative(state, _rules(attribute="wisdom"), "hero", die=15)
    assert other.modifier == 0 and other.score == 10


def test_an_actor_without_the_attribute_rolls_with_the_baseline() -> None:
    state = _fight()
    state.actors["wolf"].attributes = {}
    assert roll_initiative(state, RULES, "wolf", die=4).initiative == 4


def test_carrying_too_much_gives_disadvantage_unless_the_rule_is_off() -> None:
    state = _fight()
    state.things["anvil"] = Thing(id="anvil", name="Anvil", weight=500)
    state.actors["hero"].inventory["anvil"] = 1
    assert roll_initiative(state, RULES, "hero").edge is Edge.DISADVANTAGE
    assert len(roll_initiative(state, RULES, "hero").dice) == 2
    assert roll_initiative(state, _rules(overload_disadvantage=False), "hero").edge is None


def test_surprise_loses_the_turn_by_2014_rules_and_gives_disadvantage_by_2024_rules() -> None:
    state = _fight()
    lose = roll_initiative(state, RULES, "wolf", surprised=True)
    assert lose.surprised and lose.edge is None
    milder = roll_initiative(state, _rules(surprise="disadvantage"), "wolf", surprised=True)
    assert not milder.surprised and milder.edge is Edge.DISADVANTAGE


def test_ties_go_to_the_higher_attribute_then_to_the_players_side() -> None:
    state = _fight()
    order = ordered(
        state,
        [_c("wolf", 12), _c("rat", 12, score=14), _c("hero", 12), _c("mira", 15)],
    )
    assert [c.actor_id for c in order] == ["mira", "rat", "hero", "wolf"]


def test_the_player_party_hostiles_and_named_extras_take_part_bystanders_do_not() -> None:
    state = _fight()
    assert fighters(state, "square") == ["hero", "mira", "wolf", "rat"]
    assert fighters(state, "square", extra={"merchant"})[-1] == "merchant"
    state.actors["rat"].is_dead = True
    assert "rat" not in fighters(state, "square")


def test_start_rolls_for_everyone_in_initiative_order() -> None:
    state = _fight()
    combat = start(state, RULES, "square", surprised={"wolf"}, player_die=20)
    assert combat.round == 1 and {c.actor_id for c in combat.order} == {
        "hero",
        "mira",
        "wolf",
        "rat",
    }
    values = [c.initiative for c in combat.order]
    assert values == sorted(values, reverse=True)
    assert combat.get("hero") is not None and combat.get("hero").dice == [20]  # type: ignore[union-attr]
    assert combat.get("wolf").surprised  # type: ignore[union-attr]


def test_a_fight_that_starts_begins_with_the_first_in_the_order() -> None:
    state = _fight()
    combat = _combat(_c("wolf", 18), _c("hero", 12), _c("rat", 5))
    after, turns = turns_until_player(state, combat, from_start=True)
    assert [(t.actor_id, t.round, t.kind) for t in turns] == [("wolf", 1, "act")]
    assert after.round == 1


def test_between_two_inputs_come_those_after_the_player_and_those_before_next_round() -> None:
    state = _fight()
    combat = _combat(_c("wolf", 18), _c("hero", 12), _c("mira", 9), _c("rat", 5), round=2)
    after, turns = turns_until_player(state, combat, from_start=False)
    assert [(t.actor_id, t.round) for t in turns] == [("mira", 2), ("rat", 2), ("wolf", 3)]
    assert after.round == 3
    first, none = turns_until_player(state, _combat(_c("hero", 20), _c("wolf", 3)), from_start=True)
    assert none == [] and first.round == 1


def test_the_surprised_lose_their_first_turn_and_the_fallen_are_skipped() -> None:
    state = _fight()
    state.actors["rat"].is_dead = True
    combat = _combat(_c("wolf", 18, surprised=True), _c("rat", 15), _c("hero", 12))
    after, turns = turns_until_player(state, combat, from_start=True)
    assert [(t.actor_id, t.kind) for t in turns] == [("wolf", "surprised"), ("rat", "down")]
    assert not after.get("wolf").surprised  # type: ignore[union-attr]


def test_a_surprised_player_loses_the_turn_and_the_order_runs_on() -> None:
    """Ambushed: the wolf strikes in round 1, the player's turn is lost, the rat acts and the
    wolf strikes again in round 2 before the player can answer."""
    state = _fight()
    combat = _combat(_c("wolf", 18), _c("hero", 12, surprised=True), _c("rat", 5))
    after, turns = turns_until_player(state, combat, from_start=True)
    assert [(t.actor_id, t.round, t.kind, t.repeat) for t in turns] == [
        ("wolf", 1, "act", False),
        ("hero", 1, "surprised", False),
        ("rat", 1, "act", False),
        ("wolf", 2, "act", True),
    ]
    assert after.round == 2 and not after.get("hero").surprised  # type: ignore[union-attr]


def test_reactions_come_back_at_the_start_of_each_turn() -> None:
    state = _fight()
    combat = use_reaction(_combat(_c("hero", 12), _c("wolf", 5)), "wolf")
    assert not can_react(combat, "wolf") and can_react(combat, "hero")
    after, _ = turns_until_player(state, combat, from_start=False)
    assert can_react(after, "wolf")
    assert not can_react(_combat(_c("hero", 12), _c("wolf", 5, surprised=True)), "wolf")


def test_the_players_turn_regains_the_reaction_and_ends_a_readied_action() -> None:
    state = _fight()
    held = ReadiedAction(
        trigger="the wolf moves",
        attacks=[AttackSpec(attacker_id="hero", targets=[TargetSpec(target_id="wolf")])],
    )
    combat = use_reaction(_combat(_c("hero", 12), _c("wolf", 5)), "hero")
    combat = combat.model_copy(update={"readied": held})
    fresh = begin_player_turn(state, combat)
    assert can_react(fresh, "hero") and fresh.readied is None


def test_the_order_never_reaching_the_player_is_an_error() -> None:
    with pytest.raises(RuleViolation):
        turns_until_player(_fight(), _combat(_c("wolf", 5)), from_start=True)


def test_newcomers_roll_and_take_their_place_leavers_drop_out() -> None:
    state = _fight()
    combat = _combat(_c("hero", 12), _c("wolf", 5))
    state.actors["wolf"].location_id = "forge"  # fled
    joined = join(state, RULES, combat, "square")
    assert {c.actor_id for c in joined.order} == {"hero", "mira", "rat"}
    assert join(state, RULES, joined, "square") == joined  # nothing new


def test_a_fight_lasts_six_seconds_per_round_rounded_up_to_minutes() -> None:
    assert combat_minutes(_combat(_c("hero", 1), round=1), RULES) == 1
    assert combat_minutes(_combat(_c("hero", 1), round=10), RULES) == 1
    assert combat_minutes(_combat(_c("hero", 1), round=11), RULES) == 2
    assert combat_minutes(_combat(_c("hero", 1), round=10), _rules(round_seconds=60)) == 10


def test_passive_perception_is_ten_plus_the_perception_values() -> None:
    state = _fight()
    # wisdom 10 (+0) doubled without the perception skill, plus 10
    assert passive_perception(state, RULES, state.actors["wolf"]) == 10


def test_hiders_surprise_whoever_their_stealth_meets() -> None:
    state = _fight()
    state.actors["mira"].attributes = state.actors["mira"].attributes | {"wisdom": 30}
    sprung = ambush(state, RULES, ["wolf"], ["hero", "mira"], by_player=False)
    (roll,) = sprung.stealth
    hero, mira = sprung.notices
    assert hero.surprised == (roll.total >= hero.passive_perception)
    assert mira.passive_perception == 10 + 10 * 2  # +10 doubled without the skill
    assert not mira.surprised  # the wolf's best stealth is 20 + 2
    assert sprung.surprised == ({"hero"} if hero.surprised else set())


def test_the_players_own_die_counts_for_the_players_stealth() -> None:
    state = _fight()
    sneak = ambush(state, RULES, ["hero"], ["wolf", "rat"], by_player=True, die=20)
    assert sneak.stealth[0].die == 20 and sneak.surprised == {"wolf", "rat"}
    clumsy = ambush(state, RULES, ["hero"], ["wolf"], by_player=True, die=1)
    assert clumsy.surprised == set()


def test_only_hidden_hostiles_who_can_act_lie_in_wait() -> None:
    state = _fight()
    for name in ("wolf", "merchant"):
        state.actors[name].hidden_from_player = True
    assert lurkers(state, "square") == ["wolf"]


def test_an_unseen_attacker_has_advantage() -> None:
    state = _fight()
    bite = AttackSpec(attacker_id="wolf", targets=[TargetSpec(target_id="hero")])
    assert attack_edge(state, bite) is None
    state.actors["wolf"].hidden_from_player = True
    assert attack_edge(state, bite) is Edge.ADVANTAGE
    stab = AttackSpec(attacker_id="hero", targets=[TargetSpec(target_id="rat")])
    assert attack_edge(state, stab, unaware={"rat"}) is Edge.ADVANTAGE
    assert attack_edge(state, stab, unaware={"wolf"}) is None


def test_rule_made_attacks_use_the_wielded_weapon_and_the_player_first() -> None:
    state = _fight()
    combat = _combat(_c("wolf", 18), _c("mira", 15), _c("hero", 12), _c("rat", 5))
    assert wielded_weapon(state, state.actors["hero"]) == "sword"
    assert wielded_weapon(state, state.actors["wolf"]) is None
    bite = default_attack(state, combat, "wolf")
    assert bite is not None and bite.targets[0].target_id == "hero" and bite.weapon_id is None
    help_out = default_attack(state, combat, "mira")
    assert help_out is not None and help_out.targets[0].target_id == "wolf"
    state.actors["hero"].is_dead = True
    assert default_attack(state, combat, "rat").targets[0].target_id == "mira"  # type: ignore[union-attr]


def test_an_attack_on_a_fallen_target_finds_a_new_one() -> None:
    state = _fight()
    combat = _combat(_c("hero", 12), _c("wolf", 9), _c("rat", 5))
    swing = AttackSpec(
        attacker_id="hero",
        targets=[TargetSpec(target_id="wolf"), TargetSpec(target_id="rat")],
        area=True,
    )
    assert retarget(state, combat, swing) == swing
    state.actors["wolf"].is_dead = True
    assert [t.target_id for t in retarget(state, combat, swing).targets] == ["rat"]  # type: ignore[union-attr]
    state.actors["rat"].location_id = "forge"
    assert retarget(state, combat, swing) is None


def test_set_initiative_starts_the_fight_and_ending_the_fight_drops_the_order() -> None:
    state = _fight()
    combat = _combat(_c("hero", 12), _c("wolf", 5))
    apply(state, SetInitiative(combat=combat), RULES)
    assert state.in_combat and state.combat == combat and not invariant_violations(state)
    apply(state, SetCombat(in_combat=False), RULES)
    assert state.combat is None and not state.in_combat


def test_an_order_must_name_known_actors_once_and_hold_the_player() -> None:
    state = _fight()
    state.in_combat = True
    state.combat = _combat(_c("wolf", 5), _c("wolf", 3), _c("ghost", 1))
    problems = invariant_violations(state)
    assert "combat: unknown actor 'ghost'" in problems
    assert "combat: an actor has two places in the order" in problems
    assert "combat: the player is not in the order" in problems
    state.in_combat = False
    assert "combat: an initiative order without a fight" in invariant_violations(state)


@pytest.mark.feature("FP-102")
def test_version_2_saves_in_a_fight_load_without_an_order_and_roll_it_later() -> None:
    raw = _fight().model_dump(mode="json") | {"schema_version": 2, "in_combat": True}
    del raw["combat"]
    loaded = GameState.model_validate_json(json.dumps(migrate(raw)), strict=True)
    assert loaded.in_combat and loaded.combat is None and loaded.schema_version == 3
