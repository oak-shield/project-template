import ast
import importlib
import inspect
import re
import typing
from pathlib import Path

from harness.rules import Rule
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
INFRA_CONSTRUCTOR = re.compile(r"(Repository|Transport|Adapter|Parser|Dispatcher|UnitOfWork)$")


def _all_use_cases() -> list[tuple[str, type]]:
    return [(module, cls) for module in module_names() for cls in use_cases(module)]


def test_uc_001_perform_uses_error_handler() -> None:
    violations = [
        Violation(
            rule=Rule.UC_001,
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
    assert_no_violations(Rule.UC_001, violations)


def test_uc_002_perform_returns_result() -> None:
    violations = []
    for module, uc in _all_use_cases():
        returns = typing.get_type_hints(inspect.unwrap(uc.perform)).get("return")
        origin = typing.get_origin(returns) or returns
        if isinstance(origin, type) and issubclass(origin, Result):
            continue
        violations.append(
            Violation(
                rule=Rule.UC_002,
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__}.perform is not annotated to return Result[...]",
                location=location_of(uc.perform),
                fix="annotate `-> Result[<Success value>, <error>]` and return "
                "Success(...) / Failure(...) (src/types/result.py).",
                why="expected failures are values, not exceptions; callers branch on "
                "is_success()/is_failure().",
            )
        )
    assert_no_violations(Rule.UC_002, violations)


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
                        rule=Rule.UC_003,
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
    assert_no_violations(Rule.UC_003, violations)


def test_uc_004_use_case_has_unit_test() -> None:
    violations = []
    for module, uc in _all_use_cases():
        source = Path(inspect.getfile(uc))
        # application/<package>/use_case.py (UC-007) is tested by test_<package>.py.
        name = source.parent.name if source.name == "use_case.py" else source.stem
        expected = PROJECT_ROOT / "tests/unit/modules" / module / "application" / f"test_{name}.py"
        if expected.exists():
            continue
        violations.append(
            Violation(
                rule=Rule.UC_004,
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__} has no unit test",
                location=rel(source),
                fix=f"create {rel(expected)} covering success and failure paths with fakes "
                "(see the how-to-test skill).",
                why="use cases hold the business behaviour; the type checker cannot verify it.",
            )
        )
    assert_no_violations(Rule.UC_004, violations)


def test_uc_005_use_case_is_provided_by_container() -> None:
    violations = []
    for module, uc in _all_use_cases():
        container = container_class(module)
        # A list, not a set: a provider may provide something unhashable (providers.Object(dict)).
        provided = (
            [getattr(p, "provides", None) for p in container.providers.values()]
            if container
            else []
        )
        if any(uc is p for p in provided):
            continue
        violations.append(
            Violation(
                rule=Rule.UC_005,
                key=f"{module}.{uc.__name__}",
                message=f"{uc.__name__} is not provided by the {module} container",
                location=f"src/modules/{module}/container.py",
                fix=f"add `{_snake(uc.__name__)} = providers.Factory({uc.__name__}, ...)` "
                "wiring its dependencies.",
                why="a use case nobody can resolve from the container is unreachable code.",
            )
        )
    assert_no_violations(Rule.UC_005, violations)


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def test_uc_006_a_use_case_file_defines_only_its_use_case() -> None:
    violations = []
    for module in module_names():
        names_by_file: dict[str, set[str]] = {}
        for uc in use_cases(module):
            names_by_file.setdefault(inspect.getsourcefile(uc) or "", set()).add(uc.__name__)
        for file, use_case_names in sorted(names_by_file.items()):
            response = Path(file).with_name("response.py")
            for node in ast_of(Path(file)).body:
                if isinstance(node, ast.ClassDef) and node.name not in use_case_names:
                    violations.append(
                        Violation(
                            rule=Rule.UC_006,
                            key=f"{module}.{node.name}",
                            message=f"{node.name} is defined in a use case file",
                            location=f"{rel(file)}:{node.lineno}",
                            fix=f"move it to {rel(response)} (a response model: what the use "
                            "case returns) and re-export it from the package __init__.py.",
                            why="use_case.py holds the use case only; its response models are "
                            "its contract with presentation, in the file next to it.",
                        )
                    )
    assert_no_violations(Rule.UC_006, violations)


def _application(module: str) -> Path:
    return PROJECT_ROOT / "src/modules" / module / "application"


def test_uc_007_a_use_case_is_a_package_of_application() -> None:
    violations = []
    for module in module_names():
        application = _application(module)
        packages: dict[Path, list[str]] = {}
        for uc in use_cases(module):
            source = Path(inspect.getsourcefile(uc) or "")
            packages.setdefault(source.parent, []).append(uc.__name__)
            if source.name != "use_case.py" or source.parent.parent != application:
                violations.append(
                    Violation(
                        rule=Rule.UC_007,
                        key=f"place:{module}.{uc.__name__}",
                        message=f"{uc.__name__} is not in application/<name>/use_case.py",
                        location=rel(source),
                        fix=f"move it to {rel(application)}/<name>/use_case.py (<name>: the "
                        "snake_case verb_noun, as its provider and diagram are named), its "
                        "response models to <name>/response.py, and re-export both from "
                        "<name>/__init__.py.",
                        why="the package names the use case and keeps its response beside it.",
                    )
                )
                continue
            package = f"src.modules.{module}.application.{source.parent.name}"
            if getattr(importlib.import_module(package), uc.__name__, None) is not uc:
                violations.append(
                    Violation(
                        rule=Rule.UC_007,
                        key=f"export:{module}.{uc.__name__}",
                        message=f"{package} does not re-export {uc.__name__}",
                        location=rel(source.parent / "__init__.py"),
                        fix=f"add `from {package}.use_case import {uc.__name__}` (and its "
                        "response models) to the package __init__.py, with __all__.",
                        why="callers import the package, so use_case.py stays an internal detail.",
                    )
                )
        for package, names in sorted(packages.items()):
            if len(names) > 1:
                violations.append(
                    Violation(
                        rule=Rule.UC_007,
                        key=f"many:{module}.{package.name}",
                        message=f"{package.name} holds {len(names)} use cases: {sorted(names)}",
                        location=rel(package),
                        fix="give each use case its own package.",
                        why="one package, one use case: its name says which one.",
                    )
                )
        loose = application / "responses"
        if any(loose.glob("*.py")):  # only __pycache__ left after a branch switch is not code
            violations.append(
                Violation(
                    rule=Rule.UC_007,
                    key=f"responses:{module}",
                    message="response models live apart from their use cases",
                    location=rel(loose),
                    fix="move each response model to <name>/response.py of the use case that "
                    "returns it, re-export it from <name>/__init__.py, and delete responses/.",
                    why="a folder of loose responses hides which use case each one belongs to.",
                )
            )
    assert_no_violations(Rule.UC_007, violations)
