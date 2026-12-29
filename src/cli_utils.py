"""The CLI edge: every command runs as one flow (src/infra/observability), with its end2end id,
and is the place where an unexpected error is logged with its stack and becomes exit code 1."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import wraps
from typing import ParamSpec, Protocol, TypeVar

import click
import typer
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from src.infra.observability.flow import logged_at_edge, start_flow

logger = logging.getLogger(__name__)

END2END_KEY = "end2end_id"

P = ParamSpec("P")
T = TypeVar("T")


class Resources(Protocol):
    """What a command needs of the container: start its resources, and stop them."""

    def init_resources(self) -> Awaitable[None]: ...

    def shutdown_resources(self) -> Awaitable[None]: ...


@asynccontextmanager
async def setup_container(container: Resources) -> AsyncIterator[Resources]:
    await container.init_resources()
    try:
        yield container
    finally:
        await container.shutdown_resources()


def remember_end2end_id(ctx: typer.Context, end2end_id: str | None) -> None:
    """Keep the root option `--end2end-id` for the command's flow (call it in the root callback)."""
    ctx.obj = {**(ctx.obj if isinstance(ctx.obj, dict) else {}), END2END_KEY: end2end_id}


def _end2end_id_of_invocation() -> str | None:
    ctx = click.get_current_context(silent=True)
    obj = ctx.find_root().obj if ctx is not None else None
    value = obj.get(END2END_KEY) if isinstance(obj, dict) else None
    return value if isinstance(value, str) else None


def _flow_name(func: Callable[..., object]) -> str:
    """`example.create_note` for a command of src.modules.example; the function name otherwise."""
    parts = func.__module__.split(".")
    if parts[:2] == ["src", "modules"] and len(parts) > 2:
        return f"{parts[2]}.{func.__name__}"
    return func.__name__


def async_command(
    container: Resources,
) -> Callable[[Callable[P, Awaitable[T]]], Callable[P, T]]:
    """Run an async Typer command inside the container's resources, as one flow."""

    def decorator(func: Callable[P, Awaitable[T]]) -> Callable[P, T]:
        name = _flow_name(func)

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            end2end_id = _end2end_id_of_invocation()

            async def _run() -> T:
                async with setup_container(container):
                    with start_flow(name, "cli", end2end_id):
                        try:
                            return await func(*args, **kwargs)
                        except click.exceptions.Exit as exit_:
                            # A chosen exit code, not an error to log: raised after the flow.
                            if exit_.exit_code:
                                trace.get_current_span().set_status(
                                    Status(StatusCode.ERROR, f"exit code {exit_.exit_code}")
                                )
                            chosen_exit = exit_
                    raise chosen_exit

            try:
                return asyncio.run(_run())
            except click.exceptions.Exit:
                raise
            except Exception as exc:
                if not logged_at_edge(exc):
                    logger.exception("command %s failed: %s", name, exc)
                raise typer.Exit(1) from None

        return wrapper

    return decorator
