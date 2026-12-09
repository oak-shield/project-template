import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import wraps
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


@asynccontextmanager
async def setup_container(container: Any) -> AsyncIterator[Any]:
    await container.init_resources()
    try:
        yield container
    finally:
        await container.shutdown_resources()


def async_command(
    container: Any,
) -> Callable[[Callable[P, Awaitable[T]]], Callable[P, T]]:
    def decorator(func: Callable[P, Awaitable[T]]) -> Callable[P, T]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            async def _run() -> T:
                async with setup_container(container):
                    return await func(*args, **kwargs)

            return asyncio.run(_run())

        return wrapper

    return decorator
