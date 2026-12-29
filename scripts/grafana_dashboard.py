#!/usr/bin/env python3
"""The Grafana dashboard of the flows (observability/grafana/dashboards/flows.json), generated.

    make dashboard      # rewrite the JSON from this file; never edit the JSON by hand

The local otel-lgtm (docker-compose.yml) provisions it in the folder "Project Template".
tests/unit/infra/observability/test_dashboard.py checks that the JSON is this file's output and
that every metric, label and attribute it queries is one the application emits.
"""

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT_ROOT / "observability/grafana/dashboards/flows.json"

PROM = {"type": "prometheus", "uid": "prometheus"}
TEMPO = {"type": "tempo", "uid": "tempo"}
LOKI = {"type": "loki", "uid": "loki"}
SEL = 'service_name="$service", flow_name=~"$flow"'


def total(metric, selector, window):
    """How much a cumulative counter grew within `window`, exactly, for every kind of process.

    The last value in the window minus the value just before it. A series born inside the window
    (each CLI command is a process that exports once, when it ends; an API that just started) has
    no earlier value, and then its last value is all of it. `increase()` would miss single-sample
    series and, on the others, skip the first sample and extrapolate.
    """
    m = f"{metric}{{{selector}}}"
    return f"((last_over_time({m}[{window}]) - last_over_time({m}[{window}] offset {window})) or last_over_time({m}[{window}]))"


def panel(
    panels: list[dict[str, Any]],
    kind,
    title,
    grid,
    targets,
    datasource=PROM,
    description="",
    **extra,
):
    p = {
        "id": len(panels) + 1,
        "type": kind,
        "title": title,
        "description": description,
        "datasource": datasource,
        "gridPos": dict(zip(("x", "y", "w", "h"), grid, strict=True)),
        "targets": [
            {"refId": chr(65 + i), "datasource": datasource, **t} for i, t in enumerate(targets)
        ],
    }
    p.update(extra)
    panels.append(p)


def row(panels: list[dict[str, Any]], title, y):
    panels.append(
        {
            "id": len(panels) + 1,
            "type": "row",
            "title": title,
            "collapsed": False,
            "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
            "panels": [],
        }
    )


seconds = {"defaults": {"unit": "s"}, "overrides": []}
category_colors = {
    "defaults": {
        "unit": "s",
        "custom": {"stacking": {"mode": "normal"}, "drawStyle": "bars", "fillOpacity": 80},
    },
    "overrides": [
        {
            "matcher": {"id": "byName", "options": name},
            "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}],
        }
        for name, color in (
            ("db", "blue"),
            ("http", "orange"),
            ("storage", "purple"),
            ("queue", "yellow"),
            ("code", "green"),
        )
    ],
}


def dashboard() -> dict[str, Any]:
    panels: list[dict[str, Any]] = []
    row(panels, "Flows: one per CLI command, API request or outbox task", 0)
    panel(
        panels,
        "timeseries",
        "Executions by flow and outcome",
        (0, 1, 12, 8),
        [
            {
                "expr": f"sum by (flow_name, flow_outcome) {total('app_flow_duration_seconds_count', SEL, '$__interval')}",
                "legendFormat": "{{flow_name}} {{flow_outcome}}",
            }
        ],
        description="Finished flows per interval (app.flow.duration count).",
        fieldConfig={
            "defaults": {"custom": {"drawStyle": "bars", "fillOpacity": 80}},
            "overrides": [],
        },
    )
    panel(
        panels,
        "timeseries",
        "Duration p50 / p95 by flow (range)",
        (12, 1, 12, 8),
        [
            {
                "expr": f"histogram_quantile(0.95, sum by (le, flow_name) {total('app_flow_duration_seconds_bucket', SEL, '$__range')})",
                "legendFormat": "p95 {{flow_name}}",
            },
            {
                "expr": f"histogram_quantile(0.5, sum by (le, flow_name) {total('app_flow_duration_seconds_bucket', SEL, '$__range')})",
                "legendFormat": "p50 {{flow_name}}",
            },
        ],
        fieldConfig=seconds,
    )
    panel(
        panels,
        "stat",
        "Failed flows (range)",
        (0, 9, 6, 5),
        [
            {
                "expr": f"sum{total('app_flow_duration_seconds_count', SEL + ', flow_outcome="error"', '$__range')}"
            }
        ],
        fieldConfig={
            "defaults": {
                "thresholds": {
                    "mode": "absolute",
                    "steps": [{"color": "green", "value": None}, {"color": "red", "value": 1}],
                }
            },
            "overrides": [],
        },
    )
    panel(
        panels,
        "stat",
        "Executions (range)",
        (6, 9, 6, 5),
        [{"expr": f"sum{total('app_flow_duration_seconds_count', SEL, '$__range')}"}],
    )
    panel(
        panels,
        "table",
        "Per flow (range): executions, failures, average duration",
        (12, 9, 12, 5),
        [
            {
                "expr": f"sum by (flow_name) {total('app_flow_duration_seconds_count', SEL, '$__range')}",
                "format": "table",
                "instant": True,
            },
            {
                "expr": f"sum by (flow_name) {total('app_flow_duration_seconds_count', SEL + ', flow_outcome="error"', '$__range')}",
                "format": "table",
                "instant": True,
            },
            {
                "expr": f"sum by (flow_name) {total('app_flow_duration_seconds_sum', SEL, '$__range')} / sum by (flow_name) {total('app_flow_duration_seconds_count', SEL, '$__range')}",
                "format": "table",
                "instant": True,
            },
        ],
        transformations=[
            {"id": "merge"},
            {
                "id": "organize",
                "options": {
                    "excludeByName": {"Time": True},
                    "renameByName": {
                        "Value #A": "executions",
                        "Value #B": "failed",
                        "Value #C": "average (s)",
                    },
                },
            },
        ],
    )

    row(
        panels,
        "Where the time goes: db, http, storage, queue, and code (what no I/O span covers)",
        14,
    )
    panel(
        panels,
        "timeseries",
        "Time by category",
        (0, 15, 12, 9),
        [
            {
                "expr": f"sum by (app_io_category) {total('app_flow_time_seconds_sum', SEL, '$__interval')}",
                "legendFormat": "{{app_io_category}}",
            }
        ],
        description="Seconds spent per category, summed over the selected flows (app.flow.time).",
        fieldConfig=category_colors,
    )
    panel(
        panels,
        "piechart",
        "Share of time by category (range)",
        (12, 15, 6, 9),
        [
            {
                "expr": f"sum by (app_io_category) {total('app_flow_time_seconds_sum', SEL, '$__range')}",
                "legendFormat": "{{app_io_category}}",
                "instant": True,
            }
        ],
        fieldConfig={"defaults": {"unit": "s"}, "overrides": category_colors["overrides"]},
        options={
            "reduceOptions": {"calcs": ["lastNotNull"]},
            "pieType": "donut",
            "legend": {"displayMode": "table", "placement": "right", "values": ["percent"]},
        },
    )
    panel(
        panels,
        "bargauge",
        "Average seconds per execution, by flow and category (range)",
        (18, 15, 6, 9),
        [
            {
                "expr": f"sum by (flow_name, app_io_category) {total('app_flow_time_seconds_sum', SEL, '$__range')} / on (flow_name) group_left sum by (flow_name) {total('app_flow_duration_seconds_count', SEL, '$__range')}",
                "legendFormat": "{{flow_name}} {{app_io_category}}",
                "instant": True,
            }
        ],
        fieldConfig=seconds,
        options={"orientation": "horizontal", "displayMode": "basic"},
    )

    row(panels, "Find an execution: type its end2end id (or a prefix) above", 24)
    panel(
        panels,
        "table",
        "Traces",
        (0, 25, 12, 10),
        [
            {
                "queryType": "traceql",
                "tableType": "traces",
                "limit": 50,
                "query": '{resource.service.name="$service" && span.flow.name=~"$flow" && span.app.end2end_id=~"$end2end_id.*"}',
            }
        ],
        datasource=TEMPO,
        description="Flow spans (one per execution); open one for its waterfall.",
    )
    panel(
        panels,
        "table",
        "Failed flows",
        (12, 25, 12, 10),
        [
            {
                "queryType": "traceql",
                "tableType": "traces",
                "limit": 50,
                "query": '{resource.service.name="$service" && span.flow.name=~"$flow" && span.app.end2end_id=~"$end2end_id.*" && status=error}',
            }
        ],
        datasource=TEMPO,
    )
    panel(
        panels,
        "logs",
        "Logs",
        (0, 35, 24, 12),
        [{"expr": '{service_name="$service"} | end2end_id=~"$end2end_id.*"'}],
        datasource=LOKI,
        options={
            "showTime": True,
            "wrapLogMessage": True,
            "sortOrder": "Descending",
            "enableLogDetails": True,
        },
    )

    return {
        "uid": "project-template-flows",
        "title": "Project Template · Flows",
        "description": "Every execution is a flow (src/infra/observability): how many, how long, where the time goes, and how to find one by its end2end id.",
        "tags": ["project-template", "observability"],
        "schemaVersion": 39,
        "version": 1,
        "editable": True,
        "refresh": "30s",
        "time": {"from": "now-6h", "to": "now"},
        "templating": {
            "list": [
                {
                    "name": "service",
                    "label": "Service",
                    "type": "query",
                    "datasource": PROM,
                    "query": {
                        "query": "label_values(app_flow_duration_seconds_count, service_name)",
                        "refId": "service",
                    },
                    "definition": "label_values(app_flow_duration_seconds_count, service_name)",
                    "current": {"text": "project-template", "value": "project-template"},
                    "refresh": 2,
                },
                {
                    "name": "flow",
                    "label": "Flow",
                    "type": "query",
                    "datasource": PROM,
                    "query": {
                        "query": 'label_values(app_flow_duration_seconds_count{service_name="$service"}, flow_name)',
                        "refId": "flow",
                    },
                    "definition": 'label_values(app_flow_duration_seconds_count{service_name="$service"}, flow_name)',
                    "multi": True,
                    "includeAll": True,
                    "allValue": ".*",
                    "current": {"text": "All", "value": "$__all"},
                    "refresh": 2,
                },
                {
                    "name": "end2end_id",
                    "label": "end2end id",
                    "type": "textbox",
                    "query": "",
                    "current": {"text": "", "value": ""},
                },
            ]
        },
        "panels": panels,
    }


def render() -> str:
    return json.dumps(dashboard(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render())
    print(f"wrote {OUTPUT.relative_to(PROJECT_ROOT)}")
