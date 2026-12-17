"""ARCH-RES-001: a Result is consumed with its methods, never with isinstance (outside src/types)."""

import ast
from pathlib import Path

from harness.rules import Rule
from tests.architecture._harness import SRC_DIR, Violation, assert_no_violations, ast_of, rel

RESULT_CLASSES = {"Success", "Failure"}


def _names(node: ast.expr) -> set[str]:
    """Class names in isinstance's second argument: a name, a tuple, or an `A | B` union."""
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    if isinstance(node, ast.Tuple):
        return set().union(*(_names(e) for e in node.elts))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _names(node.left) | _names(node.right)
    return set()


def _isinstance_on_result(path: Path) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(ast_of(path))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) == 2
        and _names(node.args[1]) & RESULT_CLASSES
    ]


def test_res_001_no_isinstance_on_result() -> None:
    violations = [
        Violation(
            rule=Rule.RES_001,
            key=f"{rel(path)}:{line}",
            message="isinstance() on Success/Failure",
            location=f"{rel(path)}:{line}",
            fix="use the Result's methods: `if r.is_failure(): ... r.unwrap_error()`, then "
            "`r.unwrap()` for the value (typed, so mypy needs no isinstance).",
            why="one way to consume a Result keeps call sites uniform; isinstance couples "
            "them to the concrete classes (docs/architecture.md, Errors).",
        )
        for path in sorted(SRC_DIR.rglob("*.py"))
        if "types" not in path.relative_to(SRC_DIR).parts[:1]
        for line in _isinstance_on_result(path)
    ]
    assert_no_violations(Rule.RES_001, violations)
