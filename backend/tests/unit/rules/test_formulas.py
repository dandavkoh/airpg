import pytest

from app.domain.rules.formulas import (
    FormulaError,
    compile_formula,
    evaluate,
    normalize_variable_key,
)


@pytest.mark.feature("FP-003")
@pytest.mark.parametrize(
    ("source", "variables", "expected"),
    [
        ("10 + level", {"level": 4}, 14),
        ("floor(15 + level * 1.1)", {"level": 1}, 16),
        ("floor(20 + level * 1.2)", {"level": 5}, 26),
        ("ceil(level * (number_of_attributes / 2))", {"level": 1, "number_of_attributes": 7}, 4),
        ("level * ceil(number_of_skills / 5)", {"level": 2, "number_of_skills": 21}, 10),
        ("2 ^ 3 ^ 2", {}, 512),  # right-associative like legacy
        ("-level + 3", {"level": 1}, 2),
        ("min(1, 2, -3) + max(4, 5)", {}, 2),
        ("clamp(level, 1, 3)", {"level": 9}, 3),
        ("abs(-2.5)", {}, 2.5),
        ("round(2.5) + round(-2.5)", {}, 1),  # JS Math.round: half rounds up
        (
            "floor((attribute.strength.value - 10) / 2)",
            {"attribute": {"strength": {"value": 15}}},
            2,
        ),
        ("infinity", {}, 1e100),
        (" 7 ", {}, 7),
    ],
)
def test_evaluates_legacy_formulas(
    source: str, variables: dict[str, object], expected: float
) -> None:
    assert evaluate(source, variables) == expected


@pytest.mark.parametrize(
    "source",
    [
        "",
        "__import__('os')",
        "level.__class__",
        "(1).real",
        "open('x')",
        "[1, 2]",
        "1 if level else 2",
        "level > 1",
        "'abc'",
        "lambda: 1",
        "max(*[1])",
        "floor(x=1)",
        "1 +",
        "a; b",
        "x" * 2000,
    ],
)
def test_rejects_anything_outside_the_whitelist(source: str) -> None:
    with pytest.raises(FormulaError):
        compile_formula(source)


@pytest.mark.parametrize(
    ("source", "variables"),
    [
        ("missing + 1", {}),
        ("level / 0", {"level": 1}),
        ("10 ^ 1000", {}),
        ("attribute.luck.value", {"attribute": {}}),
        ("level", {"level": "high"}),
        ("level", {"level": True}),
        ("level", {"level": float("nan")}),
        ("attribute", {"attribute": {"x": 1}}),
    ],
)
def test_evaluation_errors_are_formula_errors(source: str, variables: dict[str, object]) -> None:
    with pytest.raises(FormulaError):
        evaluate(source, variables)


def test_normalize_variable_key() -> None:
    assert normalize_variable_key("  Sleight of Hand ") == "sleight_of_hand"
    assert normalize_variable_key("Farming/Botany") == "farming_botany"
    with pytest.raises(FormulaError):
        normalize_variable_key("---")


def test_nan_inside_a_function_is_a_formula_error() -> None:
    with pytest.raises(FormulaError):
        evaluate("floor(infinity ^ 4 - infinity ^ 4)")
