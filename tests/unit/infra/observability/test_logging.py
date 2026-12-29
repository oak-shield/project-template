import json
import logging
import sys

import pytest

from src.infra.observability.flow import start_flow
from src.infra.observability.logging import (
    JsonFormatter,
    TextFormatter,
    install_record_factory,
)
from tests.fakes.otel import RecordedSpans

logger = logging.getLogger("src.tests.observability")


def test_every_record_carries_the_ids_of_its_flow(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    install_record_factory()
    caplog.set_level(logging.INFO, logger="src")

    with start_flow("example.parse", "cli", end2end_id="demo-123"):
        logger.info("inside")

    record = next(r for r in caplog.records if r.getMessage() == "inside")
    flow = spans.named("flow example.parse")
    assert record.end2end_id == "demo-123"  # type: ignore[attr-defined]
    assert record.trace_id == format(flow.context.trace_id, "032x")  # type: ignore[attr-defined, union-attr]
    assert record.span_id == format(flow.context.span_id, "016x")  # type: ignore[attr-defined, union-attr]


def test_outside_a_flow_the_ids_are_a_dash(caplog: pytest.LogCaptureFixture) -> None:
    install_record_factory()
    caplog.set_level(logging.INFO, logger="src")

    logger.info("outside")

    [record] = caplog.records
    assert (record.end2end_id, record.trace_id, record.span_id) == ("-", "-", "-")  # type: ignore[attr-defined]


def test_installing_the_factory_twice_wraps_it_once() -> None:
    install_record_factory()
    factory = logging.getLogRecordFactory()

    install_record_factory()

    assert logging.getLogRecordFactory() is factory


def _record(message: str, exc_info: bool = False) -> logging.LogRecord:
    install_record_factory()
    info = sys.exc_info() if exc_info else None
    record = logger.makeRecord(logger.name, logging.ERROR, __file__, 1, message, (), info)
    record.end2end_id = "demo-123"
    record.trace_id = "t" * 32
    record.span_id = "s" * 16
    return record


def test_the_json_formatter_writes_one_object_with_the_ids_and_the_stack() -> None:
    try:
        raise ValueError("bad row")
    except ValueError:
        record = _record("parse failed", exc_info=True)

    line = JsonFormatter().format(record)

    data = json.loads(line)
    assert "\n" not in line
    assert data["message"] == "parse failed"
    assert data["level"] == "ERROR"
    assert data["logger"] == "src.tests.observability"
    assert data["end2end_id"] == "demo-123"
    assert data["trace_id"] == "t" * 32
    assert data["span_id"] == "s" * 16
    assert "ValueError: bad row" in data["exception"]
    assert "Traceback" in data["exception"]


def test_the_text_formatter_ends_the_line_with_the_ids() -> None:
    line = TextFormatter().format(_record("hello"))

    assert line.endswith(f"hello end2end_id=demo-123 trace_id={'t' * 32}")
