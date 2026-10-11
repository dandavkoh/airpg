"""Safe arithmetic formulas from configuration (port of legacy `formula-evaluator.js`).

Formulas are parsed with `ast` and evaluated by walking a whitelisted node set; nothing is
ever passed to `eval`. Supported: numbers, `+ - * / ^` (power, right-associative), unary
minus, parentheses, variables (dotted names walk nested mappings), `infinity` (= 1e100 as in
legacy) and the functions abs, round (JS semantics), floor, ceil, min, max, clamp.
"""

import ast
import math
import re
from collections.abc import Callable, Mapping
from functools import lru_cache

_MAX_LENGTH = 500
_INFINITY = 1e100


class FormulaError(ValueError):
    """Formula could not be parsed or evaluated."""


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def _js_round(value: float) -> float:
    return math.floor(value + 0.5)


_FUNCTIONS: dict[str, Callable[..., float]] = {
    "abs": abs,
    "round": _js_round,
    "floor": math.floor,
    "ceil": math.ceil,
    "min": min,
    "max": max,
    "clamp": _clamp,
}
_BINARY: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a**b,
}

Variables = Mapping[str, object]


def normalize_variable_key(name: str) -> str:
    """`"Sleight of Hand"` -> `"sleight_of_hand"` (legacy `normalizeVariableKey`)."""
    key = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    if not key:
        raise FormulaError(f"variable key {name!r} has no alphanumeric characters")
    return key


def _dotted_name(node: ast.expr) -> list[str] | None:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute) and not node.attr.startswith("_"):
        base = _dotted_name(node.value)
        return None if base is None else [*base, node.attr]
    return None


def _check(node: ast.expr) -> None:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        _check(node.left)
        _check(node.right)
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        _check(node.operand)
        return
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS or node.keywords:
            raise FormulaError("only abs, round, floor, ceil, min, max, clamp may be called")
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                raise FormulaError("starred arguments are not allowed")
            _check(arg)
        return
    if _dotted_name(node) is not None:
        return
    raise FormulaError(f"unsupported syntax: {type(node).__name__}")


@lru_cache(maxsize=512)
def compile_formula(source: str) -> ast.expr:
    """Parse and whitelist-check once; the result is cached per source string."""
    text = source.strip()
    if not text or len(text) > _MAX_LENGTH:
        raise FormulaError(f"formula must be 1..{_MAX_LENGTH} characters")
    try:
        tree = ast.parse(text.replace("^", "**"), mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"invalid formula {text!r}: {exc.msg}") from exc
    _check(tree.body)
    return tree.body


def _number(label: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise FormulaError(f"variable {label!r} is not a finite number")
    return float(value)


def _lookup(path: list[str], variables: Variables) -> float:
    if path == ["infinity"]:
        return _INFINITY
    current: object = variables
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            raise FormulaError(f"unknown variable {'.'.join(path)!r}")
        current = current[part]
    return _number(".".join(path), current)


def _eval(node: ast.expr, variables: Variables) -> float:
    if isinstance(node, ast.Constant):
        assert isinstance(node.value, int | float)
        return float(node.value)
    if isinstance(node, ast.BinOp):
        return _BINARY[type(node.op)](_eval(node.left, variables), _eval(node.right, variables))
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, variables)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Call):
        assert isinstance(node.func, ast.Name)
        return float(_FUNCTIONS[node.func.id](*(_eval(a, variables) for a in node.args)))
    path = _dotted_name(node)
    assert path is not None
    return _lookup(path, variables)


def evaluate(source: str, variables: Variables | None = None) -> float:
    """Evaluate a formula; any failure (unknown name, division by zero, overflow) is a
    `FormulaError`, and the result is always a finite float."""
    try:
        result = _eval(compile_formula(source), variables or {})
    except FormulaError:
        raise
    except (ArithmeticError, TypeError, ValueError) as exc:  # e.g. floor(nan)
        raise FormulaError(f"cannot evaluate {source!r}: {exc}") from exc
    if not math.isfinite(result):
        raise FormulaError(f"{source!r} did not evaluate to a finite number")
    return result
