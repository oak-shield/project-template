"""OpenTelemetry doubles: the SDK's own in-memory exporter, so tests read the real spans.

OTel lets a process set its global TracerProvider only once, so `recorded_spans()` installs one
for the whole test session and hands back the same recorder; the `spans` fixture clears it.
"""

from functools import cache

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


class RecordedSpans:
    def __init__(self, exporter: InMemorySpanExporter) -> None:
        self._exporter = exporter

    def finished(self) -> tuple[ReadableSpan, ...]:
        return self._exporter.get_finished_spans()

    def named(self, name: str) -> ReadableSpan:
        matches = [span for span in self.finished() if span.name == name]
        assert len(matches) == 1, (
            f"expected one span {name!r}, got {[s.name for s in self.finished()]}"
        )
        return matches[0]

    def clear(self) -> None:
        self._exporter.clear()


@cache
def recorded_spans() -> RecordedSpans:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return RecordedSpans(exporter)
