"""Where a flow spent its time: database, HTTP, storage, queue, and code (the rest).

A span processor collects the I/O spans of each open flow; when the flow ends, every instant of
it goes to the innermost I/O span covering it (the latest started), or to `code` if none does.
So parallel requests count once, a queue span that runs SQL counts that SQL as `db`, and the
categories add up to the flow's duration. Recorded as histograms and logged as one line.
"""

import heapq
import itertools
import logging
from dataclasses import dataclass, field

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.metrics import Meter
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor
from opentelemetry.trace import NonRecordingSpan, SpanKind, StatusCode

from src.infra.observability.flow import FLOW_ENTRYPOINT_ATTRIBUTE, FLOW_NAME_ATTRIBUTE
from src.infra.observability.tracing import CATEGORY_ATTRIBUTE, Category

logger = logging.getLogger(__name__)

_IO_KINDS = (SpanKind.CLIENT, SpanKind.PRODUCER)
_DB_ATTRIBUTES = ("db.system", "db.system.name")
_HTTP_ATTRIBUTES = ("http.request.method", "http.method")
_ORDER = (Category.DB, Category.HTTP, Category.STORAGE, Category.QUEUE, Category.CODE)
_NS = 1_000_000_000
# Seconds, from a fast query to a long backfill. The SDK's default buckets (0, 5, 10 ... 10000)
# are meant for milliseconds: in seconds, every flow under 5s would land in one bucket.
SECONDS_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    30.0,
    60.0,
    120.0,
    300.0,
    600.0,
)


@dataclass(frozen=True)
class _Interval:
    start: int
    end: int
    category: Category


@dataclass
class _OpenFlow:
    intervals: list[_Interval] = field(default_factory=list)


def category_of(span: ReadableSpan) -> Category | None:
    """The I/O category of a span, or None if its time is code."""
    attributes = span.attributes or {}
    explicit = attributes.get(CATEGORY_ATTRIBUTE)
    if explicit is not None:
        return Category(str(explicit))
    if span.kind not in _IO_KINDS:
        return None
    if any(key in attributes for key in _DB_ATTRIBUTES):
        return Category.DB
    if any(key in attributes for key in _HTTP_ATTRIBUTES):
        return Category.HTTP
    return None


def split(start: int, end: int, intervals: list[_Interval]) -> dict[Category, int]:
    """Nanoseconds of [start, end) per category: each instant to the latest started interval."""
    totals = dict.fromkeys(_ORDER, 0)
    clipped = [
        _Interval(max(i.start, start), min(i.end, end), i.category)
        for i in intervals
        if i.end > start and i.start < end
    ]
    points = sorted({start, end, *(i.start for i in clipped), *(i.end for i in clipped)})
    by_start = sorted(enumerate(clipped), key=lambda item: item[1].start)
    active: list[tuple[int, int]] = []  # (-start, index): the latest started on top
    cursor = 0
    for left, right in itertools.pairwise(points):
        while cursor < len(by_start) and by_start[cursor][1].start <= left:
            index, interval = by_start[cursor]
            heapq.heappush(active, (-interval.start, index))
            cursor += 1
        while active and clipped[active[0][1]].end <= left:
            heapq.heappop(active)
        category = clipped[active[0][1]].category if active else Category.CODE
        totals[category] += right - left
    return totals


class FlowBreakdownProcessor(SpanProcessor):
    def __init__(self, meter: Meter) -> None:
        self._flows: dict[int, _OpenFlow] = {}
        self._duration = meter.create_histogram(
            "app.flow.duration",
            unit="s",
            description="Duration of a flow, by outcome",
            explicit_bucket_boundaries_advisory=SECONDS_BUCKETS,
        )
        self._time = meter.create_histogram(
            "app.flow.time",
            unit="s",
            description="Time of a flow spent in each category",
            explicit_bucket_boundaries_advisory=SECONDS_BUCKETS,
        )

    def on_start(
        self,
        span: Span,
        parent_context: Context | None = None,  # noqa: ARG002 (SpanProcessor's signature)
    ) -> None:
        if span.attributes and FLOW_NAME_ATTRIBUTE in span.attributes:
            self._flows[span.context.trace_id] = _OpenFlow()

    def on_end(self, span: ReadableSpan) -> None:
        if span.context is None or span.start_time is None or span.end_time is None:
            return
        flow = self._flows.get(span.context.trace_id)
        if flow is None:
            return
        attributes = span.attributes or {}
        if FLOW_NAME_ATTRIBUTE in attributes:
            del self._flows[span.context.trace_id]
            self._record(span, flow)
            return
        category = category_of(span)
        if category is not None:
            flow.intervals.append(_Interval(span.start_time, span.end_time, category))

    def _record(self, span: ReadableSpan, flow: _OpenFlow) -> None:
        assert span.start_time is not None and span.end_time is not None
        attributes = span.attributes or {}
        name = str(attributes[FLOW_NAME_ATTRIBUTE])
        outcome = "error" if span.status.status_code is StatusCode.ERROR else "ok"
        duration = (span.end_time - span.start_time) / _NS
        self._duration.record(
            duration,
            {
                "flow.name": name,
                "flow.entrypoint": str(attributes.get(FLOW_ENTRYPOINT_ATTRIBUTE, "")),
                "flow.outcome": outcome,
            },
        )
        totals = split(span.start_time, span.end_time, flow.intervals)
        for category, nanoseconds in totals.items():
            self._time.record(
                nanoseconds / _NS, {"flow.name": name, CATEGORY_ATTRIBUTE: category.value}
            )
        parts = " ".join(f"{c.value} {totals[c] / _NS:.2f}s" for c in _ORDER)
        # The flow span has ended: log under its context, so the line keeps the flow's trace id.
        with trace.use_span(NonRecordingSpan(span.context)):
            logger.info("flow %s %s %.2fs: %s", name, outcome, duration, parts)

    def shutdown(self) -> None:
        self._flows.clear()
