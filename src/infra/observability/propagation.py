"""Carry a flow across a queue: the trace and the end2end id (W3C traceparent + baggage)."""

from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import context, propagate


def inject_context() -> dict[str, str]:
    """The current trace and baggage as plain strings, to store next to an enqueued task."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


@contextmanager
def continue_context(carrier: dict[str, str]) -> Iterator[None]:
    """Run the block in the trace and baggage `inject_context` stored."""
    token = context.attach(propagate.extract(carrier))
    try:
        yield
    finally:
        context.detach(token)
