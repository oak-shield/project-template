import functools
from collections.abc import Awaitable, Callable
from typing import ParamSpec, TypeVar

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from src.types.errors import ApplicationError
from src.types.result import Result

P = ParamSpec("P")
T = TypeVar("T")

OUTCOME_ATTRIBUTE = "app.use_case.outcome"

_tracer = trace.get_tracer(__name__)


def error_handler(func: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
    """Boundary of a use case: any exception escaping `func` becomes an ApplicationError.

    Expected failures should be returned as `Failure(...)`, not raised. Each call runs in a span
    named after the use case (`CreateNote.perform`); its outcome is `success`, `failure`
    (an expected Failure: not an error) or `error` (an exception: the span is marked ERROR).
    """

    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        with _tracer.start_as_current_span(
            func.__qualname__, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                result = await func(*args, **kwargs)
            except Exception as exc:
                span.set_attribute(OUTCOME_ATTRIBUTE, "error")
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise ApplicationError(str(exc)) from exc
            failed = isinstance(result, Result) and result.is_failure()
            span.set_attribute(OUTCOME_ATTRIBUTE, "failure" if failed else "success")
            return result

    wrapper.__harness_error_handler__ = True  # type: ignore[attr-defined]
    return wrapper
