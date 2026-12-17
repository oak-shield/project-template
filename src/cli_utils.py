import asyncio
import logging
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


def configure_logging(level: str) -> None:
    """Show the application's logs (logger `src`) on stderr at `level`. Idempotent.

    Only `src` is configured, not the root logger: SQLAlchemy's echo has its own handler, and
    propagating to a root handler would print its lines twice.
    """
    logger = logging.getLogger("src")
    logger.setLevel(level.upper())
    if not any(getattr(h, "_src_cli_handler", False) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        handler._src_cli_handler = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    logger.propagate = False
