import logging
from typing import Any

import pytest
from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from src.infra.observability.breakdown import SECONDS_BUCKETS, FlowBreakdownProcessor
from src.infra.observability.flow import FLOW_ENTRYPOINT_ATTRIBUTE, FLOW_NAME_ATTRIBUTE
from src.infra.observability.logging import install_record_factory
from src.infra.observability.tracing import CATEGORY_ATTRIBUTE

S = 1_000_000_000  # one second in nanoseconds


class Timeline:
    """Spans with explicit times, through a provider that only has the processor under test."""

    def __init__(self) -> None:
        self.reader = InMemoryMetricReader()
        provider = TracerProvider()
        provider.add_span_processor(
            FlowBreakdownProcessor(MeterProvider(metric_readers=[self.reader]).get_meter("test"))
        )
        self._tracer = provider.get_tracer("test")

    def flow(self, name: str, start: float) -> Span:
        return self._tracer.start_span(
            f"flow {name}",
            kind=SpanKind.SERVER,
            attributes={FLOW_NAME_ATTRIBUTE: name, FLOW_ENTRYPOINT_ATTRIBUTE: "cli"},
            start_time=int(start * S),
        )

    def span(
        self,
        parent: Span,
        start: float,
        end: float,
        kind: SpanKind = SpanKind.CLIENT,
        **attributes: Any,
    ) -> Span:
        span = self._tracer.start_span(
            "child",
            context=trace.set_span_in_context(parent),
            kind=kind,
            attributes=attributes,
            start_time=int(start * S),
        )
        span.end(end_time=int(end * S))
        return span

    def started(self, parent: Span, start: float, **attributes: Any) -> Span:
        return self._tracer.start_span(
            "child",
            context=trace.set_span_in_context(parent),
            kind=SpanKind.CLIENT,
            attributes=attributes,
            start_time=int(start * S),
        )

    def seconds(self, metric: str) -> dict[tuple[tuple[str, Any], ...], float]:
        data = self.reader.get_metrics_data()
        assert data is not None
        return {
            tuple(sorted(point.attributes.items())): point.sum
            for resource in data.resource_metrics
            for scope in resource.scope_metrics
            for found in scope.metrics
            if found.name == metric
            for point in found.data.data_points  # type: ignore[union-attr]
        }


def _time_by_category(timeline: Timeline) -> dict[str, float]:
    return {
        dict(key)["app.io.category"]: round(value, 6)
        for key, value in timeline.seconds("app.flow.time").items()
    }


def test_the_flow_time_is_split_by_category_and_the_rest_is_code(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="src")
    timeline = Timeline()
    flow = timeline.flow("example.parse", start=0)
    use_case = timeline.started(flow, 0.5)
    timeline.span(use_case, 1, 3, **{"db.system": "postgresql"})
    queue = timeline.started(use_case, 4, **{CATEGORY_ATTRIBUTE: "queue"})
    timeline.span(queue, 4.5, 5.5, **{"db.system": "postgresql"})
    queue.end(end_time=6 * S)
    # two requests in parallel (asyncio.gather): their overlap is counted once
    timeline.span(use_case, 6, 8, **{"http.request.method": "GET"})
    timeline.span(use_case, 7, 9, **{"http.request.method": "GET"})
    # the use case span itself is code, not I/O
    use_case.end(end_time=int(9.5 * S))
    flow.end(end_time=10 * S)

    assert _time_by_category(timeline) == {
        "db": 3.0,
        "queue": 1.0,
        "http": 3.0,
        "storage": 0.0,
        "code": 3.0,
    }
    [(key, total)] = timeline.seconds("app.flow.duration").items()
    assert dict(key) == {
        "flow.name": "example.parse",
        "flow.entrypoint": "cli",
        "flow.outcome": "ok",
    }
    assert total == 10.0
    assert (
        "flow example.parse ok 10.00s: db 3.00s http 3.00s storage 0.00s queue 1.00s code 3.00s"
        in caplog.messages
    )


def test_a_failed_flow_is_measured_with_the_error_outcome() -> None:
    timeline = Timeline()
    flow = timeline.flow("example.load", start=0)
    flow.set_status(Status(StatusCode.ERROR))
    flow.end(end_time=2 * S)

    [key] = timeline.seconds("app.flow.duration")
    assert dict(key)["flow.outcome"] == "error"
    assert _time_by_category(timeline)["code"] == 2.0


def test_spans_outside_a_flow_or_of_server_kind_are_not_io() -> None:
    timeline = Timeline()
    other_flow = timeline.flow("other", start=0)
    flow = timeline.flow("example.load", start=0)
    timeline.span(other_flow, 0, 1, **{"db.system": "postgresql"})
    timeline.span(flow, 0, 1, kind=SpanKind.SERVER, **{"http.request.method": "GET"})
    flow.end(end_time=2 * S)
    other_flow.end(end_time=2 * S)

    by_flow = {
        (dict(key)["flow.name"], dict(key)["app.io.category"]): value
        for key, value in timeline.seconds("app.flow.time").items()
    }
    assert by_flow[("example.load", "code")] == 2.0
    assert by_flow[("example.load", "http")] == 0.0
    assert by_flow[("other", "db")] == 1.0


def test_the_summary_line_belongs_to_the_trace_of_its_flow(
    caplog: pytest.LogCaptureFixture,
) -> None:
    install_record_factory()
    caplog.set_level(logging.INFO, logger="src")
    timeline = Timeline()
    flow = timeline.flow("example.load", start=0)
    flow.end(end_time=1 * S)

    [record] = [r for r in caplog.records if r.getMessage().startswith("flow example.load")]
    assert record.trace_id == format(flow.get_span_context().trace_id, "032x")  # type: ignore[attr-defined]


def test_the_histograms_have_buckets_in_seconds() -> None:
    timeline = Timeline()
    flow = timeline.flow("example.load", start=0)
    flow.end(end_time=int(1.5 * S))

    data = timeline.reader.get_metrics_data()
    assert data is not None
    bounds = {
        found.name: tuple(found.data.data_points[0].explicit_bounds)  # type: ignore[union-attr]
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for found in scope.metrics
    }
    assert bounds["app.flow.duration"] == SECONDS_BUCKETS
    assert bounds["app.flow.time"] == SECONDS_BUCKETS
    assert SECONDS_BUCKETS[0] <= 0.005 and SECONDS_BUCKETS[-1] >= 300
