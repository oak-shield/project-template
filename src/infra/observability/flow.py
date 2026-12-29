"""The flow: one execution of the application, from its edge (CLI, HTTP, task) to its end."""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from opentelemetry import baggage, context, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

END2END_HEADER = "X-End2End-Id"
END2END_ATTRIBUTE = "app.end2end_id"
FLOW_NAME_ATTRIBUTE = "flow.name"
FLOW_ENTRYPOINT_ATTRIBUTE = "flow.entrypoint"

Entrypoint = Literal["cli", "http", "task"]

_LOGGED = "__logged_at_edge__"

logger = logging.getLogger(__name__)
_tracer = trace.get_tracer(__name__)


def new_end2end_id() -> str:
    return uuid.uuid4().hex


def logged_at_edge(exc: BaseException) -> bool:
    """Whether a flow already logged `exc` with its stack: an outer edge must not log it again."""
    return bool(getattr(exc, _LOGGED, False))


def current_end2end_id() -> str | None:
    value = baggage.get_baggage(END2END_ATTRIBUTE)
    return str(value) if value is not None else None


@contextmanager
def start_flow(name: str, entrypoint: Entrypoint, end2end_id: str | None = None) -> Iterator[str]:
    """Run the block as the flow `name`, under `end2end_id` (a new one if the caller gave none).

    This is the error edge: an exception that escapes is logged here with its stack, recorded on
    the flow span, and raised again for the entrypoint to turn into an exit code or a response.
    Yields the end2end id.
    """
    end2end_id = end2end_id or new_end2end_id()
    token = context.attach(baggage.set_baggage(END2END_ATTRIBUTE, end2end_id))
    try:
        with _tracer.start_as_current_span(
            f"flow {name}",
            kind=SpanKind.SERVER,
            attributes={
                FLOW_NAME_ATTRIBUTE: name,
                FLOW_ENTRYPOINT_ATTRIBUTE: entrypoint,
                END2END_ATTRIBUTE: end2end_id,
            },
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                yield end2end_id
            except Exception as exc:
                logger.exception("flow %s failed: %s", name, exc)
                setattr(exc, _LOGGED, True)
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise
    finally:
        context.detach(token)
