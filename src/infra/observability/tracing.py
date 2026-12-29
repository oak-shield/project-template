"""Spans for I/O the auto-instrumentation can't see (storage, queue) or names too generically."""

import functools
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import ParamSpec, TypeVar

from opentelemetry import trace
from opentelemetry.trace import SpanKind

CATEGORY_ATTRIBUTE = "app.io.category"

P = ParamSpec("P")
T = TypeVar("T")

_tracer = trace.get_tracer(__name__)


class Category(StrEnum):
    """Where a flow spends its time. `code` is what no I/O span covers."""

    DB = "db"
    HTTP = "http"
    STORAGE = "storage"
    QUEUE = "queue"
    CODE = "code"


def traced(
    category: Category, name: str | None = None
) -> Callable[[Callable[P, Awaitable[T]]], Callable[P, Awaitable[T]]]:
    """Run the async function in a CLIENT span of `category`, named `name` or its qualname."""

    def decorator(func: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
        span_name = name or func.__qualname__

        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            with _tracer.start_as_current_span(
                span_name,
                kind=SpanKind.CLIENT,
                attributes={CATEGORY_ATTRIBUTE: category.value},
            ):
                return await func(*args, **kwargs)

        wrapper.__harness_traced__ = True  # type: ignore[attr-defined]
        return wrapper

    return decorator
