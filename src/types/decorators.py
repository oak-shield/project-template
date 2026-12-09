import functools
from collections.abc import Awaitable, Callable
from typing import ParamSpec, TypeVar

from src.types.errors import ApplicationError

P = ParamSpec("P")
T = TypeVar("T")


def error_handler(func: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
    """Boundary of a use case: any exception escaping `func` becomes an ApplicationError.

    Expected failures should be returned as `Failure(...)`, not raised.
    """

    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return await func(*args, **kwargs)
        except Exception as exc:
            raise ApplicationError(str(exc)) from exc

    wrapper.__harness_error_handler__ = True  # type: ignore[attr-defined]
    return wrapper
