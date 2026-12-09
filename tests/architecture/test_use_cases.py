import ast
import inspect
import re
import typing
from pathlib import Path

from src.types.result import Result
from tests.architecture._harness import (
    PROJECT_ROOT,
    Violation,
    assert_no_violations,
    ast_of,
    container_class,
    location_of,
    module_names,
    rel,
    use_cases,
)

# Infra objects application code must receive by injection, never build itself.
INFRA_CONSTRUCTOR = re.compile(r"(Repository|Transport|Adapter|Dispatcher|UnitOfWork)$")


def _all_use_cases() -> list[tuple[str, type]]:
    return [(module, cls) for module in module_names() for cls in use_cases(module)]


def test_uc_001_perform_uses_error_handler() -> None:
    violations = [
        Violation(
            rule="UC-001",
            key=f"{module}.{uc.__name__}",
            message=f"{uc.__name__}.perform is missing @error_handler",
            location=location_of(uc.perform),
            fix="decorate perform with @error_handler (src/types/decorators.py).",
            why="unexpected exceptions must leave a use case as ApplicationError, "
            "so presentation handles one error type.",
        )
        for module, uc in _all_use_cases()
        if not getattr(uc.perform, "__harness_error_handler__", False)
    ]
    assert_no_violations("UC-001", violations)


def test_uc_002_perform_returns_result() -> None:
    violations = []
    for module, uc in _all_use_cases():
        returns = typing.get_type_hints(inspect.unwrap(uc.perform)).get("return")
        origin = typing.get_origin(returns) or returns
        if isinstance(origin, type) and issubclass(origin, Result):
            continue
        violations.append(
            Violation(
                rule="UC-002",
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__}.perform is not annotated to return Result[...]",
                location=location_of(uc.perform),
                fix="annotate `-> Result[<Success value>, <error>]` and return "
                "Success(...) / Failure(...) (src/types/result.py).",
                why="expected failures are values, not exceptions; callers branch on "
                "is_success()/is_failure().",
            )
        )
    assert_no_violations("UC-002", violations)


def test_uc_003_application_does_not_build_infra() -> None:
    violations = []
    for module in module_names():
        for path in sorted((PROJECT_ROOT / "src/modules" / module / "application").rglob("*.py")):
            for node in ast.walk(ast_of(path)):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                if not INFRA_CONSTRUCTOR.search(name):
                    continue
                violations.append(
                    Violation(
                        rule="UC-003",
                        key=f"{rel(path)}:{name}",
                        message=f"application code instantiates {name}(...)",
                        location=f"{rel(path)}:{node.lineno}",
                        fix=(
                            "receive it in __init__ and build it in the module container.py; "
                            "for repositories use `uow.get_repository(<Repository>)`."
                        ),
                        why="use cases stay testable with fakes and never bypass the "
                        "UnitOfWork transaction.",
                    )
                )
    assert_no_violations("UC-003", violations)


def test_uc_004_use_case_has_unit_test() -> None:
    violations = []
    for module, uc in _all_use_cases():
        source = Path(inspect.getfile(uc))
        expected = (
            PROJECT_ROOT / "tests/unit/modules" / module / "application" / f"test_{source.name}"
        )
        if expected.exists():
            continue
        violations.append(
            Violation(
                rule="UC-004",
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__} has no unit test",
                location=rel(source),
                fix=f"create {rel(expected)} covering success and failure paths with fakes "
                "(see the how-to-test skill).",
                why="use cases hold the business behaviour; the type checker cannot verify it.",
            )
        )
    assert_no_violations("UC-004", violations)


def test_uc_005_use_case_is_provided_by_container() -> None:
    violations = []
    for module, uc in _all_use_cases():
        container = container_class(module)
        provided = (
            {getattr(p, "provides", None) for p in container.providers.values()}
            if container
            else set()
        )
        if uc in provided:
            continue
        violations.append(
            Violation(
                rule="UC-005",
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__} is not provided by the {module} container",
                location=f"src/modules/{module}/container.py",
                fix=f"add `{_snake(uc.__name__)} = providers.Factory({uc.__name__}, ...)` "
                "wiring its dependencies.",
                why="a use case nobody can resolve from the container is unreachable code.",
            )
        )
    assert_no_violations("UC-005", violations)


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
