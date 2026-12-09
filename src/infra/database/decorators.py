import functools
from collections.abc import Awaitable, Callable
from typing import ParamSpec, TypeVar

from sqlalchemy.exc import SQLAlchemyError

from src.infra.database.exceptions import RepositoryError

P = ParamSpec("P")
T = TypeVar("T")


def repository_error_handler(func: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return await func(*args, **kwargs)
        except SQLAlchemyError as exc:
            raise RepositoryError(str(exc)) from exc

    wrapper.__harness_repository_error_handler__ = True  # type: ignore[attr-defined]
    return wrapper
