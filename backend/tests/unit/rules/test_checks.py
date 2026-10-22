import pytest
from pydantic import ValidationError

from app.domain.errors import RuleViolation
from app.domain.rules.checks import (
    CheckRules,
    CheckSide,
    CriticalMode,
    Degree,
    Difficulty,
    Plausibility,
    automatic_degree,
    classify,
    dc_for,
    parse_difficulty,
    resolve_check,
    resolve_opposed_check,
    success_steps,
)
from app.domain.rules.dice import Rng

RULES = CheckRules()
SIDE = CheckSide(skill=1, attribute_bonus=0)


@pytest.mark.feature("FP-003")
@pytest.mark.parametrize(
    ("difficulty", "level", "dc"),
    [
        (Difficulty.TRIVIAL, 1, 0),
        (Difficulty.EASY, 1, 11),
        (Difficulty.MEDIUM, 1, 16),
        (Difficulty.HARD, 1, 21),
        (Difficulty.VERY_HARD, 1, 26),
        (Difficulty.LEGENDARY, 1, 31),
        (Difficulty.EASY, 4, 14),
        (Difficulty.MEDIUM, 10, 26),
        (Difficulty.HARD, 10, 32),
        (Difficulty.LEGENDARY, 20, 58),
    ],
)
def test_default_dc_per_difficulty_and_level(difficulty: Difficulty, level: int, dc: int) -> None:
    assert dc_for(RULES, difficulty, level) == dc


@pytest.mark.feature("BUG-01")
def test_regression_hard_is_never_below_medium() -> None:
    order = list(Difficulty)
    for level in range(1, 21):
        dcs = [dc_for(RULES, d, level) for d in order]
        assert dcs == sorted(dcs), f"level {level}: {dcs}"


@pytest.mark.feature("BUG-01")
def test_regression_misordered_dc_config_is_rejected() -> None:
    with pytest.raises(ValidationError, match="dc"):
        CheckRules(dc=RULES.dc | {Difficulty.HARD: "floor(10 + level * 1.2)"})


def test_fractional_dc_is_rounded_up_so_the_success_boundary_is_unchanged() -> None:
    rules = CheckRules(dc=RULES.dc | {Difficulty.TRIVIAL: "0.5"})
    assert dc_for(rules, Difficulty.TRIVIAL, 1) == 1


@pytest.mark.feature("FP-003")
@pytest.mark.parametrize(
    ("margin", "die", "degree"),
    [
        (20, 16, Degree.CRITICAL_SUCCESS),
        (20, 15, Degree.MAJOR_SUCCESS),  # crit margin without crit die
        (10, 20, Degree.MAJOR_SUCCESS),
        (3, 10, Degree.SUCCESS),
        (0, 10, Degree.BARELY_SUCCEEDED),
        (-1, 10, Degree.BARELY_FAILED),
        (-3, 10, Degree.FAILURE),
        (-10, 1, Degree.MAJOR_FAILURE),
        (-20, 4, Degree.CRITICAL_FAILURE),
        (-20, 5, Degree.MAJOR_FAILURE),  # crit margin without crit die
    ],
)
def test_outcome_degrees_and_inclusive_critical_thresholds(
    margin: int, die: int, degree: Degree
) -> None:
    assert classify(RULES, margin=margin, die=die, level=1) is degree


@pytest.mark.feature("FP-003")
def test_crafting_mode_uses_its_own_critical_thresholds() -> None:
    assert classify(RULES, margin=20, die=18, level=1, mode=CriticalMode.CRAFTING) is (
        Degree.MAJOR_SUCCESS
    )
    assert classify(RULES, margin=20, die=19, level=1, mode=CriticalMode.CRAFTING) is (
        Degree.CRITICAL_SUCCESS
    )
    assert classify(RULES, margin=-20, die=3, level=1, mode=CriticalMode.CRAFTING) is (
        Degree.MAJOR_FAILURE
    )


@pytest.mark.feature("FP-003")
def test_trivial_difficulty_never_fails() -> None:
    result = resolve_check(
        RULES, Rng.from_seed(1), level=4, difficulty=Difficulty.TRIVIAL, side=SIDE, die=1
    )
    assert result.dc == 0
    assert result.degree is Degree.SUCCESS
    assert result.success


@pytest.mark.feature("FP-003")
def test_location_level_feeds_dc_formula() -> None:
    # Legacy server.dc_formula_outcome: easy = level + 10 at level 4, die 10 → margin -4 → failure
    rules = CheckRules(dc=RULES.dc | {Difficulty.EASY: "level + 10"})
    side = CheckSide(skill=0, attribute_bonus=0)
    result = resolve_check(
        rules, Rng.from_seed(1), level=4, difficulty=Difficulty.EASY, side=side, die=10
    )
    assert (result.dc, result.margin, result.degree) == (14, -4, Degree.FAILURE)


@pytest.mark.feature("FP-003")
def test_configured_margins_use_location_level() -> None:
    margins = RULES.outcome_margins.model_copy(
        update={"critical_success": "level + 20", "major_success": "level + 5"}
    )
    rules = CheckRules(dc=RULES.dc | {Difficulty.EASY: "6"}, outcome_margins=margins)
    side = CheckSide(skill=0, attribute_bonus=0)
    result = resolve_check(
        rules, Rng.from_seed(1), level=4, difficulty=Difficulty.EASY, side=side, die=16
    )
    assert (result.margin, result.degree) == (10, Degree.MAJOR_SUCCESS)


@pytest.mark.feature("FP-003")
def test_total_adds_skill_attribute_and_circumstances() -> None:
    side = CheckSide(skill=3, attribute_bonus=2)
    result = resolve_check(
        RULES,
        Rng.from_seed(1),
        level=1,
        difficulty=Difficulty.EASY,
        side=side,
        circumstances=[2, -1],
        die=10,
    )
    assert (result.total, result.margin, result.circumstance) == (16, 5, 1)
    assert result.degree is Degree.SUCCESS


@pytest.mark.feature("FP-003")
def test_missing_skill_doubles_the_attribute_bonus() -> None:
    result = resolve_check(
        RULES,
        Rng.from_seed(1),
        level=1,
        difficulty=Difficulty.EASY,
        side=CheckSide(skill=None, attribute_bonus=2),
        die=10,
    )
    assert result.total == 14
    assert result.attribute_bonus == 4


@pytest.mark.feature("TI-04")
def test_rolled_check_is_reproducible_with_the_same_seed() -> None:
    a = resolve_check(RULES, Rng.from_seed(5), level=3, difficulty=Difficulty.MEDIUM, side=SIDE)
    b = resolve_check(RULES, Rng.from_seed(5), level=3, difficulty=Difficulty.MEDIUM, side=SIDE)
    assert a == b
    assert 1 <= a.die <= 20


@pytest.mark.feature("BUG-04")
@pytest.mark.parametrize("label", ["impossible", "", "n/a", "Opposed"])
def test_regression_unknown_difficulty_is_an_error_not_a_free_success(label: str) -> None:
    with pytest.raises(RuleViolation) as info:
        parse_difficulty(label)
    assert info.value.code == "unknown_difficulty"


def test_difficulty_labels_are_normalized_like_legacy() -> None:
    assert parse_difficulty(" Very Hard ") is Difficulty.VERY_HARD
    assert parse_difficulty("very-hard") is Difficulty.VERY_HARD


@pytest.mark.feature("BUG-05")
@pytest.mark.parametrize("die", [0, 21, -5, 100])
def test_regression_die_override_is_bounded(die: int) -> None:
    with pytest.raises(RuleViolation) as info:
        resolve_check(
            RULES, Rng.from_seed(1), level=1, difficulty=Difficulty.EASY, side=SIDE, die=die
        )
    assert info.value.code == "die_out_of_range"


@pytest.mark.feature("BUG-05")
@pytest.mark.parametrize("circumstances", [[6], [-6], [5, 5, 1], [-4, -4, -4]])
def test_regression_circumstance_modifiers_are_bounded(circumstances: list[int]) -> None:
    with pytest.raises(RuleViolation) as info:
        resolve_check(
            RULES,
            Rng.from_seed(1),
            level=1,
            difficulty=Difficulty.EASY,
            side=SIDE,
            circumstances=circumstances,
            die=10,
        )
    assert info.value.code == "circumstance_out_of_range"


@pytest.mark.feature("FP-003")
def test_plausibility_shortcuts() -> None:
    assert automatic_degree(Plausibility.TRIVIAL) is Degree.AUTOMATIC_SUCCESS
    assert automatic_degree(Plausibility.IMPLAUSIBLE) is Degree.IMPLAUSIBLE_FAILURE
    assert automatic_degree(Plausibility.PLAUSIBLE) is None
    assert Degree.AUTOMATIC_SUCCESS.success and not Degree.IMPLAUSIBLE_FAILURE.success


@pytest.mark.feature("FP-004")
def test_opposed_check_compares_both_totals() -> None:
    rng = Rng.from_seed(11)
    probe = Rng.from_seed(11)
    probe.randint(1, 20)
    opponent_die = probe.randint(1, 20)
    result = resolve_opposed_check(
        RULES,
        rng,
        level=1,
        side=CheckSide(skill=4, attribute_bonus=1),
        opponent=CheckSide(skill=2, attribute_bonus=0),
        circumstances=[1],
    )
    assert result.opponent_die == opponent_die
    assert result.opponent_total == opponent_die + 2
    assert result.margin == result.total - result.opponent_total
    assert result.dc is None and result.difficulty is None


@pytest.mark.feature("FP-004")
def test_opposed_tie_goes_to_the_actor() -> None:
    for seed in range(200):
        result = resolve_opposed_check(
            RULES, Rng.from_seed(seed), level=1, side=SIDE, opponent=SIDE
        )
        if result.margin == 0:
            assert result.degree is Degree.BARELY_SUCCEEDED and result.success
            return
    pytest.fail("no tie in 200 seeds")


@pytest.mark.feature("FP-004")
def test_opposed_check_win_and_loss() -> None:
    strong = CheckSide(skill=40, attribute_bonus=0)
    weak = CheckSide(skill=0, attribute_bonus=0)
    assert resolve_opposed_check(
        RULES, Rng.from_seed(1), level=1, side=strong, opponent=weak
    ).success
    assert not resolve_opposed_check(
        RULES, Rng.from_seed(1), level=1, side=weak, opponent=strong
    ).success


def test_outcome_margin_order_is_validated() -> None:
    bad = RULES.outcome_margins.model_copy(update={"success": "15"})
    with pytest.raises(ValidationError, match="outcome margins"):
        CheckRules(outcome_margins=bad)
    with pytest.raises(ValidationError):
        CheckRules(dc=RULES.dc | {Difficulty.EASY: "unknown_var"})


def test_numeric_config_values_are_accepted_like_legacy_yaml() -> None:
    rules = CheckRules.model_validate(
        {
            "dc": {d.value: 5 * i for i, d in enumerate(Difficulty)},
            "critical_thresholds": {
                "normal": {"success": 17, "failure": 3},
                "crafting": {"success": 19.5, "failure": 2},
            },
        }
    )
    assert dc_for(rules, Difficulty.LEGENDARY, 1) == 25
    assert classify(rules, margin=20, die=16, level=1) is Degree.MAJOR_SUCCESS


@pytest.mark.feature("FP-003")
@pytest.mark.parametrize("mode", list(CriticalMode))
@pytest.mark.parametrize("level", range(1, 21))
def test_success_steps_name_the_least_total_for_each_success_grade(
    level: int, mode: CriticalMode
) -> None:
    """The ladder shown while the die rolls agrees with `classify` at every step: the step's total
    reaches its grade, one less does not (the critical step also needs its natural die)."""
    against = 17
    steps = success_steps(RULES, against=against, level=level, mode=mode)
    assert [s.degree for s in steps] == [
        Degree.BARELY_SUCCEEDED,
        Degree.SUCCESS,
        Degree.MAJOR_SUCCESS,
        Degree.CRITICAL_SUCCESS,
    ]
    assert [s.total for s in steps] == sorted(s.total for s in steps)
    for step in steps:
        die = step.die_at_least or 10
        assert classify(RULES, margin=step.total - against, die=die, level=level, mode=mode) == (
            step.degree
        )
        below = classify(RULES, margin=step.total - 1 - against, die=die, level=level, mode=mode)
        assert below != step.degree
    critical = steps[-1]
    assert critical.die_at_least is not None
    no_crit_die = critical.die_at_least - 1
    assert (
        classify(RULES, margin=critical.total - against, die=no_crit_die, level=level, mode=mode)
        == Degree.MAJOR_SUCCESS
    )
