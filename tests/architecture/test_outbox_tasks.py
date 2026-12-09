import importlib

from src.modules.outbox.application.decorator import TASK_REGISTRY
from tests.architecture._harness import Violation, assert_no_violations, import_all_src, location_of


def _src_tasks() -> dict[str, object]:
    import_all_src()
    # Tests also declare @task functions; only production tasks are checked.
    return {name: fn for name, fn in TASK_REGISTRY.items() if name.startswith("src.")}


def test_task_001_tasks_live_in_application() -> None:
    violations = [
        Violation(
            rule="TASK-001",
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
    assert_no_violations("TASK-001", violations)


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
                rule="TASK-002",
                key=name,
                message=f"Task name '{name}' does not resolve back to the task function",
                location=location_of(fn),
                fix="declare the @task at module level (not nested in a function or "
                "conditional) and don't rebind its name.",
                why="the worker imports tasks by task_name; an unresolvable name means "
                "enqueued jobs can never run.",
            )
        )
    assert_no_violations("TASK-002", violations)
