from collections.abc import Awaitable, Callable
from typing import Any, ParamSpec, TypeVar, overload

P = ParamSpec("P")
R = TypeVar("R")

TaskFn = Callable[..., Awaitable[Any]]
TASK_REGISTRY: dict[str, TaskFn] = {}


@overload
def task(fn: Callable[P, Awaitable[R]], /) -> Callable[P, Awaitable[R]]: ...


@overload
def task(
    *, run_after_minutes: int | None = ...
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]: ...


def task(fn=None, *, run_after_minutes: int | None = None):
    def decorator(f):
        name = f"{f.__module__}.{f.__qualname__}"
        existing = TASK_REGISTRY.get(name)
        if existing is not None and existing is not f:
            raise ValueError(f"Task already registered under '{name}'")
        TASK_REGISTRY[name] = f
        f.task_name = name
        f.run_after_minutes = run_after_minutes
        return f

    if fn is not None:
        return decorator(fn)
    return decorator
