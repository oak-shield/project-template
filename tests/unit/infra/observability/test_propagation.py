from opentelemetry import trace

from src.infra.observability.flow import current_end2end_id, start_flow
from src.infra.observability.propagation import continue_context, inject_context
from tests.fakes.otel import RecordedSpans


def test_a_carried_context_continues_the_trace_and_the_end2end_id(spans: RecordedSpans) -> None:
    with start_flow("example.sync", "cli", end2end_id="demo-123"):
        carrier = inject_context()
        trace_id = trace.get_current_span().get_span_context().trace_id

    assert current_end2end_id() is None
    with continue_context(carrier):
        assert current_end2end_id() == "demo-123"
        assert trace.get_current_span().get_span_context().trace_id == trace_id
    assert current_end2end_id() is None


def test_the_carrier_is_plain_strings_ready_for_a_json_column(spans: RecordedSpans) -> None:
    with start_flow("example.sync", "cli", end2end_id="demo-123"):
        carrier = inject_context()

    assert set(carrier) == {"traceparent", "baggage"}
    assert all(isinstance(value, str) for value in carrier.values())
    assert "demo-123" in carrier["baggage"]
