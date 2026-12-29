"""The OpenTelemetry SDK: providers, exporters and the flow breakdown. Built only here.

`provide_observability` is an AppContainer Resource: it installs the providers as the process's
globals on `init_resources()` and flushes them on `shutdown_resources()`. Nothing runs at import.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from src.infra.observability.breakdown import FlowBreakdownProcessor

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Telemetry:
    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    logger_provider: LoggerProvider | None  # None: logs only go to stderr

    def shutdown(self) -> None:
        """Flush what is buffered and stop the exporters."""
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()
        if self.logger_provider is not None:
            self.logger_provider.shutdown()


def build_telemetry(service_name: str, environment: str, otlp_endpoint: str) -> Telemetry:
    """The providers, exporting over OTLP/HTTP to `otlp_endpoint` (empty: export nothing).

    Flows are measured either way: the breakdown processor logs each flow's time per category.
    """
    resource = Resource.create(
        {"service.name": service_name, "deployment.environment.name": environment}
    )
    endpoint = otlp_endpoint.rstrip("/")

    readers: list[MetricReader] = []
    if endpoint:
        readers.append(
            PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics"))
        )
    meter_provider = MeterProvider(resource=resource, metric_readers=readers)

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        FlowBreakdownProcessor(meter_provider.get_meter("src.infra.observability"))
    )
    logger_provider: LoggerProvider | None = None
    if endpoint:
        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
        )
        logger_provider = LoggerProvider(resource=resource)
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{endpoint}/v1/logs"))
        )
    return Telemetry(tracer_provider, meter_provider, logger_provider)


def provide_observability(
    service_name: str, environment: str, otlp_endpoint: str
) -> Iterator[Telemetry]:
    telemetry = build_telemetry(service_name, environment, otlp_endpoint)
    trace.set_tracer_provider(telemetry.tracer_provider)
    metrics.set_meter_provider(telemetry.meter_provider)
    handler: logging.Handler | None = None
    if telemetry.logger_provider is not None:
        handler = LoggingHandler(logger_provider=telemetry.logger_provider)
        logging.getLogger("src").addHandler(handler)
    try:
        yield telemetry
    finally:
        if handler is not None:
            logging.getLogger("src").removeHandler(handler)
        telemetry.shutdown()
