import pytest
from opentelemetry.trace import StatusCode

from src.types.decorators import error_handler
from src.types.errors import ApplicationError
from src.types.result import Failure, Result, Success
from tests.fakes.otel import RecordedSpans


class LoadNotes:
    def __init__(self, outcome: Result[int, str] | Exception) -> None:
        self.outcome = outcome

    @error_handler
    async def perform(self) -> Result[int, str]:
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


async def test_a_use_case_runs_in_a_span_named_after_it(spans: RecordedSpans) -> None:
    result = await LoadNotes(Success(3)).perform()

    assert result.unwrap() == 3
    span = spans.named("LoadNotes.perform")
    assert span.status.status_code is StatusCode.UNSET
    assert span.attributes is not None
    assert span.attributes["app.use_case.outcome"] == "success"


async def test_an_expected_failure_is_an_outcome_not_an_error(spans: RecordedSpans) -> None:
    await LoadNotes(Failure("partner is down")).perform()

    span = spans.named("LoadNotes.perform")
    assert span.status.status_code is StatusCode.UNSET
    assert span.attributes["app.use_case.outcome"] == "failure"  # type: ignore[index]


async def test_an_unexpected_error_marks_the_span_and_becomes_an_application_error(
    spans: RecordedSpans,
) -> None:
    with pytest.raises(ApplicationError, match="disk full"):
        await LoadNotes(OSError("disk full")).perform()

    span = spans.named("LoadNotes.perform")
    assert span.status.status_code is StatusCode.ERROR
    assert span.attributes["app.use_case.outcome"] == "error"  # type: ignore[index]
    assert [event.attributes["exception.type"] for event in span.events] == ["OSError"]  # type: ignore[index]
