import pytest

from app.domain.characters.actor import (
    Actor,
    CharacterRules,
    add_status_effect,
    check_side,
    effective_attribute,
    max_health,
    new_actor,
    remove_status_effect,
)
from app.domain.characters.needs import (
    Direction,
    Magnitude,
    NeedBarDefinition,
    NeedBarSet,
    apply_need_change,
    default_need_bars,
    init_need_bars,
    is_active,
    threshold,
    tick_need_bars,
)
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.status_effects import EffectModifier, NeedBarDelta, StatusEffect
from app.domain.characters.ticks import advance_time
from app.domain.errors import RuleViolation

RULES = CharacterRules(base_health_per_level=10)  # max health 20 at level 1
NEEDS = default_need_bars()
QUIET = NeedBarSet(
    bars={"focus": NeedBarDefinition(id="focus", name="Focus", min=0, max=100, player=True)}
)


def hero(is_npc: bool = False) -> Actor:
    return new_actor(RULES, SkillRegistry.default(), id="hero", name="Hero", is_npc=is_npc)


def effect(id: str = "buff", minutes: int | None = None, **kwargs: object) -> StatusEffect:
    return StatusEffect(
        id=id, name=id, description=f"{id} effect", remaining_minutes=minutes, **kwargs
    )  # type: ignore[arg-type]


# --- FP-038 status effects -------------------------------------------------------------


@pytest.mark.feature("FP-038")
def test_effect_modifiers_apply_to_attributes_skills_and_max_health() -> None:
    actor = hero()
    actor.health = 10
    add_status_effect(
        actor,
        RULES,
        effect(
            attributes=[EffectModifier(target="constitution", amount=4)],
            skills=[EffectModifier(target="stealth", amount=2)],
        ),
    )
    assert effective_attribute(actor, "constitution") == 14
    assert check_side(actor, RULES, skill="stealth", attribute=None).skill == 3
    assert (max_health(actor, RULES), actor.health) == (24, 14)
    assert remove_status_effect(actor, RULES, "buff")
    assert (max_health(actor, RULES), actor.health) == (20, 14)  # gained health is kept
    assert not remove_status_effect(actor, RULES, "buff")


@pytest.mark.feature("FP-038")
def test_adding_an_effect_with_the_same_id_replaces_it() -> None:
    actor = hero()
    add_status_effect(actor, RULES, effect(minutes=5))
    add_status_effect(actor, RULES, effect(minutes=30))
    assert [e.remaining_minutes for e in actor.status_effects] == [30]


@pytest.mark.feature("FP-038")
def test_effect_expires_exactly_at_the_end_of_its_duration() -> None:
    actor = hero()
    add_status_effect(actor, RULES, effect(minutes=10))
    assert advance_time(actor, RULES, QUIET, 9) == []
    assert actor.status_effects[0].remaining_minutes == 1
    assert advance_time(actor, RULES, QUIET, 1) == ["buff"]
    assert actor.status_effects == []


@pytest.mark.feature("FP-038")
def test_permanent_effects_never_expire() -> None:
    actor = hero()
    add_status_effect(actor, RULES, effect())
    advance_time(actor, RULES, QUIET, 1_000_000)
    assert len(actor.status_effects) == 1


@pytest.mark.feature("FP-038")
def test_need_bar_deltas_apply_only_while_the_effect_is_active() -> None:
    actor = hero()
    init_need_bars(actor, QUIET)
    add_status_effect(
        actor, RULES, effect(minutes=5, need_bars=[NeedBarDelta(bar="focus", delta=-2)])
    )
    advance_time(actor, RULES, QUIET, 60)
    assert actor.need_bars["focus"] == 90


@pytest.mark.feature("FP-038")
def test_health_deltas_run_after_regeneration_like_legacy() -> None:
    actor = hero()
    add_status_effect(
        actor, RULES, effect(minutes=5, need_bars=[NeedBarDelta(bar="health", delta=-1)])
    )
    advance_time(actor, RULES, QUIET, 5)
    assert actor.health == 15  # regen ran first at full health, then the effect


@pytest.mark.feature("FP-038")
def test_expiring_max_health_buff_only_clamps() -> None:
    actor = hero()
    add_status_effect(
        actor,
        RULES,
        effect(minutes=3, attributes=[EffectModifier(target="constitution", amount=4)]),
    )
    assert actor.health == 24
    advance_time(actor, RULES, QUIET, 3)
    assert actor.health == 20


@pytest.mark.feature("FP-038")
def test_time_never_runs_backwards() -> None:
    with pytest.raises(RuleViolation) as info:
        advance_time(hero(), RULES, QUIET, -1)
    assert info.value.code == "time_backwards"


# --- FP-039 need bars -----------------------------------------------------------------


@pytest.mark.feature("FP-039")
def test_default_need_bars_come_from_yaml() -> None:
    assert set(NEEDS.bars) == {"food", "stamina", "rest", "mana"}
    food = NEEDS.bars["food"]
    assert (food.min, food.max, food.change_per_minute, food.player, food.party) == (
        0,
        1000,
        -0.7,
        True,
        False,
    )
    assert len(food.thresholds) == 8


@pytest.mark.feature("FP-039")
def test_players_and_npcs_store_their_audience_bars() -> None:
    player, npc = hero(), hero(is_npc=True)
    init_need_bars(player, NEEDS)
    init_need_bars(npc, NEEDS)
    assert player.need_bars == {"food": 1000, "stamina": 1000, "rest": 1000, "mana": 1000}
    assert set(npc.need_bars) == {"stamina", "mana"}


@pytest.mark.feature("FP-039")
def test_audience_rules() -> None:
    party_only = NeedBarDefinition(id="morale", name="Morale", party=True)
    outsider_only = NeedBarDefinition(id="suspicion", name="Suspicion", non_party=True)
    npc, player = hero(is_npc=True), hero()
    assert not is_active(party_only, npc, in_party=False, was_in_party=False)
    assert is_active(party_only, npc, in_party=True, was_in_party=False)
    assert is_active(party_only, npc, in_party=False, was_in_party=True)  # party history
    assert is_active(outsider_only, npc, in_party=False, was_in_party=True)
    assert not is_active(outsider_only, npc, in_party=True, was_in_party=False)
    assert not is_active(party_only, player, in_party=True, was_in_party=True)


@pytest.mark.feature("FP-039")
def test_changes_use_per_bar_then_global_magnitudes_and_clamp() -> None:
    actor = hero()
    init_need_bars(actor, NEEDS)
    change = apply_need_change(actor, NEEDS, "food", Direction.DECREASE, Magnitude.SMALL)
    assert (change.previous, change.value) == (1000, 990)  # food's own table
    apply_need_change(actor, NEEDS, "stamina", Direction.DECREASE, Magnitude.LARGE)
    assert actor.need_bars["stamina"] == 300  # global table: decrease large 700
    apply_need_change(actor, NEEDS, "stamina", Direction.DECREASE, Magnitude.LARGE)
    assert actor.need_bars["stamina"] == 0
    full = apply_need_change(actor, NEEDS, "stamina", Direction.INCREASE, Magnitude.ALL)
    assert full.value == 1000 and full.hidden_from_history
    empty = apply_need_change(actor, NEEDS, "food", Direction.DECREASE, Magnitude.ALL)
    assert empty.value == 0 and not empty.hidden_from_history


@pytest.mark.feature("FP-039")
def test_fallback_fractions_when_no_table_has_a_value() -> None:
    actor = hero()
    init_need_bars(actor, QUIET)
    expected = {Magnitude.SMALL: 90, Magnitude.MEDIUM: 82.5, Magnitude.LARGE: 75}
    for magnitude, value in expected.items():
        actor.need_bars["focus"] = 100
        assert (
            apply_need_change(actor, QUIET, "focus", Direction.DECREASE, magnitude).value == value
        )


@pytest.mark.feature("FP-039")
@pytest.mark.parametrize(
    ("value", "name"), [(0, "Starving"), (260, "Hungry"), (949.9, "Satisfied"), (1000, "Stuffed")]
)
def test_threshold_is_the_highest_at_or_below_the_value(value: float, name: str) -> None:
    found = threshold(NEEDS.bars["food"], value)
    assert found is not None and found.name == name
    assert "%CHARACTER%" in found.sentence


@pytest.mark.feature("FP-039")
def test_tick_moves_active_bars_by_rate_and_clamps() -> None:
    actor = hero()
    init_need_bars(actor, NEEDS)
    actor.need_bars["stamina"] = 0
    tick_need_bars(actor, NEEDS, 60)
    assert actor.need_bars["food"] == pytest.approx(958)
    assert actor.need_bars["stamina"] == 1000  # +50/min, clamped
    tick_need_bars(actor, NEEDS, 100_000)
    assert actor.need_bars["food"] == 0


@pytest.mark.feature("FP-039")
def test_inactive_bars_do_not_tick_and_cannot_be_changed() -> None:
    morale = NeedBarDefinition(id="morale", name="Morale", party=True, change_per_minute=-1)
    needs = NeedBarSet(bars={"morale": morale})
    npc = hero(is_npc=True)
    init_need_bars(npc, needs)
    tick_need_bars(npc, needs, 10, in_party=False)
    assert npc.need_bars["morale"] == 100
    tick_need_bars(npc, needs, 10, in_party=True)
    assert npc.need_bars["morale"] == 90
    with pytest.raises(RuleViolation) as info:
        apply_need_change(npc, needs, "morale", Direction.INCREASE, Magnitude.SMALL)
    assert info.value.code == "inactive_need_bar"
    with pytest.raises(RuleViolation) as info:
        apply_need_change(npc, needs, "food", Direction.INCREASE, Magnitude.SMALL)
    assert info.value.code == "unknown_need_bar"
