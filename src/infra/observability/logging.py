"""Logs that carry the ids of their flow, as text (dev) or one JSON object per line (prod).

The ids are put on every `LogRecord` when it is created (a record factory), so they reach any
handler: ours, the OTLP one, pytest's `caplog`, and records of libraries too. A filter would not
do: a filter on a logger does not run for the records of its child loggers.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any, Literal

from opentelemetry import trace

from src.infra.observability.flow import current_end2end_id

LogFormat = Literal["text", "json"]

_HANDLER_MARK = "_src_observability_handler"
_FACTORY_MARK = "_src_observability_factory"


def install_record_factory() -> None:
    """Add `end2end_id`, `trace_id` and `span_id` (or "-") to every log record. Idempotent."""
    previous = logging.getLogRecordFactory()
    if getattr(previous, _FACTORY_MARK, False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        span = trace.get_current_span().get_span_context()
        record.end2end_id = current_end2end_id() or "-"
        record.trace_id = format(span.trace_id, "032x") if span.is_valid else "-"
        record.span_id = format(span.span_id, "016x") if span.is_valid else "-"
        return record

    setattr(factory, _FACTORY_MARK, True)
    logging.setLogRecordFactory(factory)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__(
            "%(asctime)s %(levelname)s %(name)s %(message)s "
            "end2end_id=%(end2end_id)s trace_id=%(trace_id)s"
        )


class JsonFormatter(logging.Formatter):
    """One JSON object per line; the stack, if any, under `exception`."""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "end2end_id": getattr(record, "end2end_id", "-"),
            "trace_id": getattr(record, "trace_id", "-"),
            "span_id": getattr(record, "span_id", "-"),
        }
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False, default=str)


def configure_logging(level: str, log_format: LogFormat = "text") -> None:
    """Show the application's logs (logger `src`) on stderr at `level`. Idempotent.

    Only `src` is configured, not the root logger: SQLAlchemy's echo has its own handler, and
    propagating to a root handler would print its lines twice.
    """
    install_record_factory()
    logger = logging.getLogger("src")
    logger.setLevel(level.upper())
    formatter = JsonFormatter() if log_format == "json" else TextFormatter()
    handler = next((h for h in logger.handlers if getattr(h, _HANDLER_MARK, False)), None)
    if handler is None:
        handler = logging.StreamHandler()
        setattr(handler, _HANDLER_MARK, True)
        logger.addHandler(handler)
    handler.setFormatter(formatter)
    logger.propagate = False
