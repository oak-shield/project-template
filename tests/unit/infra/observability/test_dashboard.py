"""The Grafana dashboard (observability/grafana/) queries only what the application emits."""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import SpanKind

from src.infra.observability.breakdown import FlowBreakdownProcessor
from src.infra.observability.flow import (
    END2END_ATTRIBUTE,
    FLOW_ENTRYPOINT_ATTRIBUTE,
    FLOW_NAME_ATTRIBUTE,
)

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DASHBOARD = PROJECT_ROOT / "observability/grafana/dashboards/flows.json"
# Labels Prometheus and Loki add themselves (resource attributes, histogram bucket).
BACKEND_LABELS = {"service_name", "le"}
# The record factory's log attribute (src/infra/observability/logging.py): a Loki label.
LOG_END2END = "end2end_id"


def _generator() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "grafana_dashboard", PROJECT_ROOT / "scripts/grafana_dashboard.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _emitted() -> tuple[set[str], set[str]]:
    """Prometheus metric and label names of what FlowBreakdownProcessor records for one flow."""
    reader = InMemoryMetricReader()
    provider = TracerProvider()
    provider.add_span_processor(
        FlowBreakdownProcessor(MeterProvider(metric_readers=[reader]).get_meter("test"))
    )
    provider.get_tracer("test").start_span(
        "flow x",
        kind=SpanKind.SERVER,
        attributes={FLOW_NAME_ATTRIBUTE: "x", FLOW_ENTRYPOINT_ATTRIBUTE: "cli"},
    ).end()
    data = reader.get_metrics_data()
    assert data is not None
    metrics: set[str] = set()
    labels: set[str] = set()
    for resource in data.resource_metrics:
        for scope in resource.scope_metrics:
            for metric in scope.metrics:
                base = f"{metric.name.replace('.', '_')}_{'seconds' if metric.unit == 's' else ''}"
                metrics |= {f"{base}_bucket", f"{base}_count", f"{base}_sum"}
                for point in metric.data.data_points:
                    labels |= {key.replace(".", "_") for key in (point.attributes or {})}
    return metrics, labels


def _targets(kind: str) -> list[dict[str, Any]]:
    dashboard = json.loads(DASHBOARD.read_text())
    return [
        target
        for panel in dashboard["panels"]
        if panel.get("datasource", {}).get("uid") == kind
        for target in panel["targets"]
    ]


def test_the_json_is_the_generators_output() -> None:
    assert DASHBOARD.read_text() == _generator().render(), "run `make dashboard`"


def test_every_metric_and_label_queried_in_prometheus_is_emitted() -> None:
    metrics, labels = _emitted()
    expressions = [target["expr"] for target in _targets("prometheus")]
    assert expressions

    queried_metrics = {m for e in expressions for m in re.findall(r"\b(app_[a-z_]+)\{", e)}
    queried_labels = {
        label
        for e in expressions
        for label in re.findall(r"(\w+)\s*=~?\s*\"", e)
        + [x.strip() for group in re.findall(r"(?:by|on) \(([^)]*)\)", e) for x in group.split(",")]
    }
    assert queried_metrics and queried_metrics <= metrics
    assert queried_labels <= labels | BACKEND_LABELS


def test_traces_and_logs_are_searched_by_the_attributes_the_flow_sets() -> None:
    traceql = " ".join(target["query"] for target in _targets("tempo"))
    logql = " ".join(target["expr"] for target in _targets("loki"))

    assert f"span.{FLOW_NAME_ATTRIBUTE}" in traceql
    assert f"span.{END2END_ATTRIBUTE}" in traceql
    assert f"| {LOG_END2END}=~" in logql
