"""Skill checks, opposed checks, DCs and outcome degrees (FP-003, FP-004).

Ported from legacy `server.js` `resolveActionOutcome` / `classifyOutcomeMargin` and
`utils/{dc,outcome-margin,critical-threshold}-formulas.js`, with BUG-01, BUG-04 and BUG-05
fixed. See docs/rules.md.
"""

import math
import re
from collections.abc import Sequence
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.domain.errors import RuleViolation
from app.domain.rules.dice import Rng
from app.domain.rules.formulas import FormulaError, evaluate

# Config is validated for every level in this range (covers the level cap of 20).
VALIDATED_LEVELS = range(1, 21)
D20 = (1, 20)


class Difficulty(StrEnum):
    TRIVIAL = "trivial"
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    VERY_HARD = "very_hard"
    LEGENDARY = "legendary"


class Degree(StrEnum):
    CRITICAL_SUCCESS = "critical_success"
    MAJOR_SUCCESS = "major_success"
    SUCCESS = "success"
    BARELY_SUCCEEDED = "barely_succeeded"
    BARELY_FAILED = "barely_failed"
    FAILURE = "failure"
    MAJOR_FAILURE = "major_failure"
    CRITICAL_FAILURE = "critical_failure"
    AUTOMATIC_SUCCESS = "automatic_success"
    IMPLAUSIBLE_FAILURE = "implausible_failure"

    @property
    def success(self) -> bool:
        return self in _SUCCESSES


_SUCCESSES = {
    Degree.CRITICAL_SUCCESS,
    Degree.MAJOR_SUCCESS,
    Degree.SUCCESS,
    Degree.BARELY_SUCCEEDED,
    Degree.AUTOMATIC_SUCCESS,
}


class Plausibility(StrEnum):
    TRIVIAL = "trivial"
    PLAUSIBLE = "plausible"
    IMPLAUSIBLE = "implausible"


class CriticalMode(StrEnum):
    NORMAL = "normal"
    CRAFTING = "crafting"


class _Frozen(BaseModel):
    # YAML configs write plain numbers (`success: 16`); formulas are strings.
    model_config = ConfigDict(frozen=True, extra="forbid", coerce_numbers_to_str=True)


class OutcomeMargins(_Frozen):
    critical_success: str = "20"
    major_success: str = "10"
    success: str = "3"
    barely_succeeded: str = "0"
    failure: str = "-3"
    major_failure: str = "-10"
    critical_failure: str = "-20"

    def at(self, level: int) -> dict[str, float]:
        return {key: evaluate(value, {"level": level}) for key, value in self}


class CriticalThresholds(_Frozen):
    """Inclusive natural-die thresholds: die >= success / die <= failure."""

    success: str
    failure: str


class CheckRules(_Frozen):
    """Check formulas (legacy `config.default.yaml` `formulas`, BUG-01 corrected)."""

    dc: dict[Difficulty, str] = {
        Difficulty.TRIVIAL: "0",
        Difficulty.EASY: "10 + level",
        Difficulty.MEDIUM: "floor(15 + level * 1.1)",
        Difficulty.HARD: "floor(20 + level * 1.2)",
        Difficulty.VERY_HARD: "floor(25 + level * 1.3)",
        Difficulty.LEGENDARY: "floor(30 + level * 1.4)",
    }
    outcome_margins: OutcomeMargins = OutcomeMargins()
    critical_thresholds: dict[CriticalMode, CriticalThresholds] = {
        CriticalMode.NORMAL: CriticalThresholds(success="16", failure="4"),
        CriticalMode.CRAFTING: CriticalThresholds(success="19", failure="2"),
    }
    max_circumstance_entry: int = 5
    max_circumstance_total: int = 10

    @model_validator(mode="after")
    def _validate_formulas(self) -> Self:
        if set(self.dc) != set(Difficulty) or set(self.critical_thresholds) != set(CriticalMode):
            raise ValueError("dc and critical_thresholds need an entry for every key")
        try:
            for level in VALIDATED_LEVELS:
                dcs = [dc_for(self, d, level) for d in Difficulty]
                if dcs != sorted(dcs):
                    raise ValueError(f"dc must not decrease with difficulty (level {level}: {dcs})")
                m = self.outcome_margins.at(level)
                if not (
                    m["critical_success"]
                    >= m["major_success"]
                    >= m["success"]
                    >= m["barely_succeeded"]
                    > m["failure"]
                    >= m["major_failure"]
                    >= m["critical_failure"]
                ):
                    raise ValueError(f"outcome margins are out of order at level {level}: {m}")
                for mode in CriticalMode:
                    _critical_at(self, mode, level)
        except FormulaError as exc:
            raise ValueError(f"invalid formula: {exc}") from exc
        return self


class CheckSide(BaseModel):
    """One participant. `skill=None` means the actor lacks the skill."""

    skill: int | None
    attribute_bonus: int


class CheckResult(BaseModel):
    difficulty: Difficulty | None
    dc: int | None
    die: int
    skill: int
    attribute_bonus: int
    circumstance: int
    total: int
    opponent_die: int | None = None
    opponent_total: int | None = None
    margin: int
    degree: Degree

    @property
    def success(self) -> bool:
        return self.degree.success


def parse_difficulty(label: str) -> Difficulty:
    """Normalize like legacy (`"Very Hard"` -> very_hard); unknown labels are an error (BUG-04)."""
    key = re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")
    try:
        return Difficulty(key)
    except ValueError:
        raise RuleViolation("unknown_difficulty", f"unknown difficulty {label!r}") from None


def automatic_degree(plausibility: Plausibility) -> Degree | None:
    """Trivial actions succeed and implausible ones fail without a roll."""
    return {
        Plausibility.TRIVIAL: Degree.AUTOMATIC_SUCCESS,
        Plausibility.IMPLAUSIBLE: Degree.IMPLAUSIBLE_FAILURE,
    }.get(plausibility)


def dc_for(rules: CheckRules, difficulty: Difficulty, level: int) -> int:
    """DC rounded up, so an integer total succeeds exactly when it would against the raw value."""
    return math.ceil(evaluate(rules.dc[difficulty], {"level": level}))


def _critical_at(rules: CheckRules, mode: CriticalMode, level: int) -> tuple[float, float]:
    thresholds = rules.critical_thresholds[mode]
    variables = {"level": level}
    return evaluate(thresholds.success, variables), evaluate(thresholds.failure, variables)


def classify(
    rules: CheckRules,
    *,
    margin: int,
    die: int,
    level: int,
    mode: CriticalMode = CriticalMode.NORMAL,
    difficulty: Difficulty | None = None,
) -> Degree:
    m = rules.outcome_margins.at(level)
    crit_success, crit_failure = _critical_at(rules, mode, level)
    if margin >= m["critical_success"]:
        degree = Degree.CRITICAL_SUCCESS if die >= crit_success else Degree.MAJOR_SUCCESS
    elif margin >= m["major_success"]:
        degree = Degree.MAJOR_SUCCESS
    elif margin >= m["success"]:
        degree = Degree.SUCCESS
    elif margin >= m["barely_succeeded"]:
        degree = Degree.BARELY_SUCCEEDED
    elif margin <= m["critical_failure"]:
        degree = Degree.CRITICAL_FAILURE if die <= crit_failure else Degree.MAJOR_FAILURE
    elif margin <= m["major_failure"]:
        degree = Degree.MAJOR_FAILURE
    elif margin <= m["failure"]:
        degree = Degree.FAILURE
    else:
        degree = Degree.BARELY_FAILED
    if difficulty is Difficulty.TRIVIAL and degree not in (
        Degree.SUCCESS,
        Degree.MAJOR_SUCCESS,
        Degree.CRITICAL_SUCCESS,
    ):
        return Degree.SUCCESS
    return degree


class GradeStep(BaseModel):
    """The least total that reaches a success grade (FP-003 display)."""

    degree: Degree
    total: int
    #: a critical success also needs at least this natural die
    die_at_least: int | None = None


def success_steps(
    rules: CheckRules, *, against: int, level: int, mode: CriticalMode = CriticalMode.NORMAL
) -> list[GradeStep]:
    """The least total for each success grade against a DC or an opposing total, from the
    configured margins; mirrors `classify` (margin >= m  <=>  total >= ceil(against + m)).
    Not meant for `trivial` difficulty, where every roll is at least a success."""
    m = rules.outcome_margins.at(level)
    crit_success, _ = _critical_at(rules, mode, level)

    def least(key: str) -> int:
        return math.ceil(against + m[key])

    return [
        GradeStep(degree=Degree.BARELY_SUCCEEDED, total=least("barely_succeeded")),
        GradeStep(degree=Degree.SUCCESS, total=least("success")),
        GradeStep(degree=Degree.MAJOR_SUCCESS, total=least("major_success")),
        GradeStep(
            degree=Degree.CRITICAL_SUCCESS,
            total=least("critical_success"),
            die_at_least=math.ceil(crit_success),
        ),
    ]


def bounded_circumstance(modifiers: Sequence[int], max_entry: int, max_total: int) -> int:
    """Sum of circumstance modifiers; out-of-range entries or totals are rejected (BUG-05)."""
    total = sum(modifiers)
    if any(abs(m) > max_entry for m in modifiers) or abs(total) > max_total:
        raise RuleViolation(
            "circumstance_out_of_range",
            f"circumstance modifiers must be within ±{max_entry} each "
            f"and ±{max_total} in total, got {list(modifiers)}",
        )
    return total


def _circumstance(rules: CheckRules, modifiers: Sequence[int]) -> int:
    return bounded_circumstance(
        modifiers, rules.max_circumstance_entry, rules.max_circumstance_total
    )


def roll_d20(rng: Rng, die: int | None = None) -> int:
    """A d20, or a validated override (1..20, BUG-05)."""
    if die is None:
        return rng.randint(*D20)
    if not D20[0] <= die <= D20[1]:
        raise RuleViolation("die_out_of_range", f"die override must be 1..20, got {die}")
    return die


def _side_total(side: CheckSide, die: int) -> tuple[int, int]:
    bonus = side.attribute_bonus * (2 if side.skill is None else 1)
    return die + (side.skill or 0) + bonus, bonus


def side_total(side: CheckSide, die: int) -> int:
    """`die + skill + attribute bonus (doubled without skill)`; with 10 for the die it is the
    passive score (D&D passive perception)."""
    return _side_total(side, die)[0]


def resolve_check(
    rules: CheckRules,
    rng: Rng,
    *,
    level: int,
    difficulty: Difficulty,
    side: CheckSide,
    circumstances: Sequence[int] = (),
    die: int | None = None,
    mode: CriticalMode = CriticalMode.NORMAL,
) -> CheckResult:
    """1d20 + skill + attribute bonus (doubled without skill) + circumstances vs DC."""
    circumstance = _circumstance(rules, circumstances)
    die = roll_d20(rng, die)
    base, bonus = _side_total(side, die)
    total = base + circumstance
    dc = dc_for(rules, difficulty, level)
    margin = total - dc
    return CheckResult(
        difficulty=difficulty,
        dc=dc,
        die=die,
        skill=side.skill or 0,
        attribute_bonus=bonus,
        circumstance=circumstance,
        total=total,
        margin=margin,
        degree=classify(
            rules, margin=margin, die=die, level=level, mode=mode, difficulty=difficulty
        ),
    )


def resolve_opposed_check(
    rules: CheckRules,
    rng: Rng,
    *,
    level: int,
    side: CheckSide,
    opponent: CheckSide,
    circumstances: Sequence[int] = (),
    die: int | None = None,
) -> CheckResult:
    """Both sides roll 1d20; the actor's circumstances apply only to the actor. Ties go to
    the actor (margin 0 = barely succeeded). The caller ensures actor != opponent."""
    circumstance = _circumstance(rules, circumstances)
    die = roll_d20(rng, die)
    opponent_die = rng.randint(*D20)
    base, bonus = _side_total(side, die)
    total = base + circumstance
    opponent_total, _ = _side_total(opponent, opponent_die)
    margin = total - opponent_total
    return CheckResult(
        difficulty=None,
        dc=None,
        die=die,
        skill=side.skill or 0,
        attribute_bonus=bonus,
        circumstance=circumstance,
        total=total,
        opponent_die=opponent_die,
        opponent_total=opponent_total,
        margin=margin,
        degree=classify(rules, margin=margin, die=die, level=level),
    )
