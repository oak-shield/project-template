import ast
import importlib
import inspect

from harness.rules import Rule
from src.modules.outbox.application.decorator import TASK_REGISTRY
from tests.architecture._harness import (
    MODULES_DIR,
    Violation,
    assert_no_violations,
    ast_of,
    import_all_src,
    location_of,
    rel,
)


def _src_tasks() -> dict[str, object]:
    import_all_src()
    # Tests also declare @task functions; only production tasks are checked.
    return {name: fn for name, fn in TASK_REGISTRY.items() if name.startswith("src.")}


def test_task_001_tasks_live_in_application() -> None:
    violations = [
        Violation(
            rule=Rule.TASK_001,
            key=name,
            message=f"Task {name} is declared outside an application/ package",
            location=location_of(fn),
            fix="move the @task function to src/modules/<module>/application/.",
            why="tasks are use-case entry points run by the worker; infra and presentation "
            "must not hold business behaviour.",
        )
        for name, fn in _src_tasks().items()
        if ".application." not in f"{fn.__module__}."  # type: ignore[attr-defined]
    ]
    assert_no_violations(Rule.TASK_001, violations)


def test_task_002_task_name_is_importable() -> None:
    violations = []
    for name, fn in _src_tasks().items():
        module_name, _, qualname = name.rpartition(".")
        target: object = None
        if "<locals>" not in name:
            module_name = fn.__module__  # type: ignore[attr-defined]
            qualname = fn.__qualname__  # type: ignore[attr-defined]
            target = importlib.import_module(module_name)
            for part in qualname.split("."):
                target = getattr(target, part, None)
        if target is fn:
            continue
        violations.append(
            Violation(
                rule=Rule.TASK_002,
                key=name,
                message=f"Task name '{name}' does not resolve back to the task function",
                location=location_of(fn),
                fix="declare the @task at module level (not nested in a function or "
                "conditional) and don't rebind its name.",
                why="the worker imports tasks by task_name; an unresolvable name means "
                "enqueued jobs can never run.",
            )
        )
    assert_no_violations(Rule.TASK_002, violations)


def _injections(fn: object) -> list[tuple[str, str]]:
    """(parameter, provider path) for each `Provide["a.b"]` default of a task."""
    from dependency_injector.wiring import Provide

    signature = inspect.signature(inspect.unwrap(fn))  # type: ignore[arg-type]
    return [
        (name, param.default.provider)
        for name, param in signature.parameters.items()
        if isinstance(param.default, Provide) and isinstance(param.default.provider, str)
    ]


def _resolves(path: str) -> bool:
    from src.appcontainer import AppContainer

    target: object = AppContainer
    for part in path.split("."):
        if not hasattr(target, part):
            return False
        target = getattr(target, part)
    return True


def test_task_003_injections_resolve_in_the_app_container() -> None:
    from src.appcontainer import AppContainer

    config = AppContainer.wiring_config
    wired_modules = set(config.modules)
    wired_packages = tuple(f"{package}." for package in config.packages)
    violations = []
    for name, fn in _src_tasks().items():
        injections = _injections(fn)
        module = name.rpartition(".")[0]
        if injections and module not in wired_modules and not module.startswith(wired_packages):
            violations.append(
                Violation(
                    rule=Rule.TASK_003,
                    key=f"wiring:{name}",
                    message=f"task {name} uses Provide[...] but {module} is not wired",
                    location=location_of(fn),
                    fix="wire it: its tasks package in AppContainer.wiring_config.packages "
                    "(src/appcontainer.py).",
                    why="an unwired module gets the Provide marker itself instead of the "
                    "provider: the task fails only when the worker runs it.",
                )
            )
        violations += [
            Violation(
                rule=Rule.TASK_003,
                key=f"provider:{name}.{param}",
                message=f'task {name}: Provide["{path}"] does not resolve in AppContainer',
                location=location_of(fn),
                fix=f'point {param} to an existing provider, "<module>.<provider>" as in '
                'AppContainer (e.g. "example.create_note").',
                why="a wrong path only fails in production, inside the outbox worker.",
            )
            for param, path in injections
            if not _resolves(path)
        ]
    assert_no_violations(Rule.TASK_003, violations)


def _enqueues_outside_a_unit_of_work(tree: ast.Module) -> list[int]:
    """Lines of `.enqueue(...)` calls that are not inside an `async with` block."""
    lines: list[int] = []

    def visit(node: ast.AST, in_async_with: bool) -> None:
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "enqueue"
            and not in_async_with
        ):
            lines.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, in_async_with or isinstance(node, ast.AsyncWith))

    visit(tree, False)
    return lines


def test_task_004_enqueue_inside_the_unit_of_work() -> None:
    violations = [
        Violation(
            rule=Rule.TASK_004,
            key=f"{rel(path)}:{line}",
            message="a task is enqueued outside `async with <uow>`",
            location=f"{rel(path)}:{line}",
            fix="enqueue inside the same `async with self.__uow as uow:` that writes the data the "
            "task is about: `await uow.get_repository(TaskOutboxRepository).enqueue(...)`.",
            why="the data and its task must commit together or not at all (transactional "
            "outbox); outside the UoW a task can exist for data that was rolled back, or be lost.",
        )
        for path in sorted(MODULES_DIR.glob("*/application/**/*.py"))
        for line in _enqueues_outside_a_unit_of_work(ast_of(path))
    ]
    assert_no_violations(Rule.TASK_004, violations)


def test_task_005_one_task_per_file_in_a_tasks_package() -> None:
    by_module: dict[str, list[str]] = {}
    for name in _src_tasks():
        module, _, function = name.rpartition(".")
        by_module.setdefault(module, []).append(function)

    violations = []
    for module, functions in sorted(by_module.items()):
        package, _, file = module.rpartition(".")
        owner = module.split(".")[2]  # src.modules.<m>....
        for function in functions:
            if not package.endswith(".application.tasks") or file != function:
                violations.append(
                    Violation(
                        rule=Rule.TASK_005,
                        key=f"place:{module}.{function}",
                        message=f"task {function} lives in {module}",
                        location=f"{module.replace('.', '/')}.py",
                        fix=f"move it to its own file: src/modules/{owner}/application/tasks/"
                        f"{function}.py.",
                        why="one task per file, named after it: a task is found by its name, "
                        "and its file holds only what it needs.",
                    )
                )
        if len(functions) > 1:
            violations.append(
                Violation(
                    rule=Rule.TASK_005,
                    key=f"many:{module}",
                    message=f"{module} defines {len(functions)} tasks: {', '.join(functions)}",
                    location=f"{module.replace('.', '/')}.py",
                    fix="split them: one application/tasks/<task>.py per task.",
                    why="one task per file, named after it.",
                )
            )
    assert_no_violations(Rule.TASK_005, violations)


JSON_SCALARS: frozenset[object] = frozenset({str, int, float, bool, type(None)})


def _is_json(annotation: object) -> bool:
    """Whether a value of this type survives a JSON round trip unchanged."""
    import types
    import typing

    if annotation in JSON_SCALARS:
        return True
    origin, args = typing.get_origin(annotation), typing.get_args(annotation)
    if origin in (typing.Union, types.UnionType):
        return all(_is_json(arg) for arg in args)
    if origin is list:
        return len(args) == 1 and _is_json(args[0])
    if origin is dict:
        return len(args) == 2 and args[0] is str and _is_json(args[1])
    return False


def non_json_parameters(fn: object) -> list[str]:
    """Parameters of a task that its JSON payload can't carry: unannotated, or not JSON types.
    The ones injected with `Provide[...]` are left out."""
    import typing

    from dependency_injector.wiring import Provide

    target = inspect.unwrap(fn)  # type: ignore[arg-type]
    hints = typing.get_type_hints(target)
    flagged = []
    for name, param in inspect.signature(target).parameters.items():
        if isinstance(param.default, Provide):
            continue
        if name not in hints or not _is_json(hints[name]):
            flagged.append(name)
    return flagged


def test_task_006_parameters_are_json_types() -> None:
    violations = [
        Violation(
            rule=Rule.TASK_006,
            key=f"{name}:{param}",
            message=f"Task {name} takes '{param}', which a JSON payload can't carry as is",
            location=location_of(fn),
            fix="annotate it with a JSON type (str, int, float, bool, None, list[...], "
            "dict[str, ...]) and convert inside the task, e.g. `file_id: str` then "
            "`uuid.UUID(file_id)`.",
            why=Rule.TASK_006.value.why + ".",
        )
        for name, fn in _src_tasks().items()
        for param in non_json_parameters(fn)
    ]
    assert_no_violations(Rule.TASK_006, violations)
