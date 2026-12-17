"""ARCH-PRES-001: presentation never discards the Result of a use case's perform()."""

import ast

from harness.rules import Rule
from tests.architecture._harness import (
    MODULES_DIR,
    Violation,
    assert_no_violations,
    ast_of,
    module_names,
    rel,
)


def _discarded_performs(tree: ast.Module) -> list[int]:
    """Lines with `await <x>.perform(...)` as a whole statement: the Result is thrown away."""
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Await)
        and isinstance(call := node.value.value, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "perform"
    ]


def test_pres_001_presentation_uses_the_result_of_perform() -> None:
    violations = [
        Violation(
            rule=Rule.PRES_001,
            key=f"{rel(path)}:{line}",
            message="the Result of perform() is discarded",
            location=f"{rel(path)}:{line}",
            fix="handle the Result: on Failure, echo the error (err=True) and "
            "`raise typer.Exit(1)` (see src/modules/example/presentation/cli.py).",
            why="a failure that only lives in a discarded value is silent: the command "
            "exits 0 and nobody notices (docs/architecture.md, Errors).",
        )
        for module in module_names()
        for path in sorted((MODULES_DIR / module / "presentation").glob("*.py"))
        for line in _discarded_performs(ast_of(path))
    ]
    assert_no_violations(Rule.PRES_001, violations)


OUTPUT_CALLS = {"echo", "secho", "print"}


def _output_calls(tree: ast.Module) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in OUTPUT_CALLS:
                found.append((node.lineno, name))
    return found


def test_pres_002_output_only_in_presenters() -> None:
    violations = [
        Violation(
            rule=Rule.PRES_002,
            key=f"{rel(path)}:{line}",
            message=f"{name}() outside presentation/presenters/",
            location=f"{rel(path)}:{line}",
            fix="move the output to a presenter in presentation/presenters/ and call it from "
            "the command (docs/architecture.md, Presentation).",
            why="commands orchestrate; presenters own what each channel shows, so CLI and "
            "HTTP output stay in one place per use case.",
        )
        for module in module_names()
        for path in sorted((MODULES_DIR / module / "presentation").rglob("*.py"))
        if "presenters" not in path.relative_to(MODULES_DIR / module / "presentation").parts
        for line, name in _output_calls(ast_of(path))
    ]
    assert_no_violations(Rule.PRES_002, violations)


LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}


def _calls(node: ast.AST, names: set[str], owner: str | None = None) -> bool:
    for call in ast.walk(node):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            continue
        target = call.func.value
        if call.func.attr in names and (
            owner is None or (isinstance(target, ast.Name) and target.id == owner)
        ):
            return True
    return False


def test_pres_003_presenters_log_what_they_show() -> None:
    violations = [
        Violation(
            rule=Rule.PRES_003,
            key=f"{rel(path)}:{fn.name}",
            message=f"{fn.name}() shows output but logs nothing",
            location=f"{rel(path)}:{fn.lineno}",
            fix="log the same outcome with the module logger at the matching level: success "
            "-> logger.info, expected Failure -> logger.warning, unexpected error -> "
            "logger.error(..., exc_info=exc).",
            why="echo is for people at the terminal; the log is the operational record that "
            "is kept and searched. An outcome only echoed is lost (docs/architecture.md).",
        )
        for module in module_names()
        for path in sorted((MODULES_DIR / module / "presentation" / "presenters").rglob("*.py"))
        for fn in ast.walk(ast_of(path))
        if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef)
        and _output_calls(fn)  # type: ignore[arg-type]
        and not _calls(fn, LOG_METHODS, owner="logger")
    ]
    assert_no_violations(Rule.PRES_003, violations)
