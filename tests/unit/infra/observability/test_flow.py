import logging

import pytest
from opentelemetry.trace import StatusCode

from src.infra.observability.flow import (
    END2END_ATTRIBUTE,
    FLOW_ENTRYPOINT_ATTRIBUTE,
    FLOW_NAME_ATTRIBUTE,
    current_end2end_id,
    logged_at_edge,
    start_flow,
)
from tests.fakes.otel import RecordedSpans


def test_the_flow_uses_the_end2end_id_its_caller_gives(spans: RecordedSpans) -> None:
    with start_flow("example.create_note", "cli", end2end_id="demo-123"):
        seen = current_end2end_id()

    assert seen == "demo-123"
    span = spans.named("flow example.create_note")
    assert span.attributes is not None
    assert span.attributes[END2END_ATTRIBUTE] == "demo-123"
    assert span.attributes[FLOW_NAME_ATTRIBUTE] == "example.create_note"
    assert span.attributes[FLOW_ENTRYPOINT_ATTRIBUTE] == "cli"


def test_without_an_end2end_id_the_flow_generates_one(spans: RecordedSpans) -> None:
    with start_flow("example.parse", "cli"):
        seen = current_end2end_id()

    assert seen is not None
    assert len(seen) == 32
    assert spans.named("flow example.parse").attributes[END2END_ATTRIBUTE] == seen  # type: ignore[index]


def test_the_end2end_id_does_not_outlive_its_flow(spans: RecordedSpans) -> None:
    with start_flow("example.parse", "cli", end2end_id="inside"):
        pass

    assert current_end2end_id() is None


def test_an_error_escaping_the_flow_is_logged_with_its_stack_and_raised_again(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR, logger="src")

    with pytest.raises(RuntimeError, match="boom"), start_flow("example.parse", "cli", "e2e-1"):
        raise RuntimeError("boom")

    [record] = caplog.records
    assert record.exc_info is not None
    assert record.exc_info[1] is not None
    assert str(record.exc_info[1]) == "boom"
    assert "example.parse" in record.getMessage()
    span = spans.named("flow example.parse")
    assert span.status.status_code is StatusCode.ERROR
    assert [event.name for event in span.events] == ["exception"]


def test_an_error_the_flow_logged_is_marked_so_no_outer_edge_logs_it_again(
    spans: RecordedSpans,
) -> None:
    with pytest.raises(RuntimeError) as raised, start_flow("example.parse", "cli"):
        raise RuntimeError("boom")

    assert logged_at_edge(raised.value)
    assert not logged_at_edge(RuntimeError("never seen by a flow"))
