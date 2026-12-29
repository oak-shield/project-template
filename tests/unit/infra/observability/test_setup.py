import logging

import pytest
from opentelemetry.trace import SpanKind

from src.infra.observability.flow import FLOW_ENTRYPOINT_ATTRIBUTE, FLOW_NAME_ATTRIBUTE
from src.infra.observability.setup import build_telemetry


def test_the_telemetry_names_the_service_and_its_environment() -> None:
    telemetry = build_telemetry("project-template", "staging", otlp_endpoint="")

    attributes = telemetry.tracer_provider.resource.attributes
    assert attributes["service.name"] == "project-template"
    assert attributes["deployment.environment.name"] == "staging"
    telemetry.shutdown()


def test_without_an_endpoint_nothing_is_exported_but_flows_are_still_measured(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="src")
    telemetry = build_telemetry("svc", "local", otlp_endpoint="")

    tracer = telemetry.tracer_provider.get_tracer("test")
    tracer.start_span(
        "flow example.load",
        kind=SpanKind.SERVER,
        attributes={FLOW_NAME_ATTRIBUTE: "example.load", FLOW_ENTRYPOINT_ATTRIBUTE: "cli"},
    ).end()

    assert telemetry.logger_provider is None
    assert any(message.startswith("flow example.load ok ") for message in caplog.messages)
    telemetry.shutdown()


def test_with_an_endpoint_logs_are_exported_too() -> None:
    telemetry = build_telemetry("svc", "local", otlp_endpoint="http://localhost:4318")

    assert telemetry.logger_provider is not None
    telemetry.shutdown()
