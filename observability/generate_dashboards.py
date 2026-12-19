"""Generate the provisioned LocalKart Grafana dashboards.

Run from the LocalKart directory with: python observability/generate_dashboards.py
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dashboards"
METRIC = "traces_span_metrics_calls_total"
DURATION = "traces_span_metrics_duration_milliseconds_bucket"
# A recent live multi-service checkout trace (17 spans across 6 services) so the
# waterfall and correlated-log panels show data on first load. Users can replace
# it by clicking a trace ID or pasting a newer one.
DEFAULT_TRACE_ID = "f39f1ab12a7d6088b29221b35d198709"


def ds(kind, variable):
    return {"type": kind, "uid": "${" + variable + "}"}


def prometheus(expr, legend=None, instant=False):
    target = {
        "refId": "A",
        "datasource": ds("prometheus", "ds_prometheus"),
        "expr": expr,
        "editorMode": "code",
        "instant": instant,
        "range": not instant,
    }
    if legend:
        target["legendFormat"] = legend
    return target


def loki(expr, instant=False):
    return {
        "refId": "A",
        "datasource": ds("loki", "ds_loki"),
        "expr": expr,
        "queryType": "instant" if instant else "range",
    }


def tempo(query):
    return {
        "refId": "A",
        "datasource": ds("tempo", "ds_tempo"),
        "query": query,
        "queryType": "traceql",
        "limit": 25,
        "tableType": "traces",
    }


def panel(pid, title, kind, x, y, w, h, target, unit="short", description=""):
    source = {"prometheus": "prometheus", "loki": "loki", "tempo": "tempo"}.get(
        target["datasource"]["type"]
    )
    normalized_title = title.lower()
    thresholds = [{"color": "green", "value": None}]
    if "error" in normalized_title:
        thresholds.extend(
            [{"color": "orange", "value": 5}, {"color": "red", "value": 10}]
        )
    elif "p95" in normalized_title or "p99" in normalized_title or "latency" in normalized_title:
        thresholds.extend(
            [{"color": "orange", "value": 1000}, {"color": "red", "value": 2000}]
        )
    elif "memory" in normalized_title or "saturation" in normalized_title:
        thresholds.extend(
            [{"color": "orange", "value": 75}, {"color": "red", "value": 90}]
        )
    result = {
        "id": pid,
        "title": title,
        "type": kind,
        "description": description,
        "datasource": ds(source, "ds_" + source),
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "thresholds": {
                    "mode": "absolute",
                    "steps": thresholds,
                },
            },
            "overrides": [],
        },
    }
    if kind == "stat":
        result["options"] = {
            "colorMode": "value",
            "graphMode": "area",
            "justifyMode": "auto",
            "orientation": "auto",
            "reduceOptions": {
                "calcs": ["lastNotNull"],
                "fields": "",
                "values": False,
            },
            "textMode": "auto",
        }
    elif kind == "timeseries":
        result["fieldConfig"]["defaults"]["custom"] = {
            "drawStyle": "line",
            "lineWidth": 2,
            "fillOpacity": 12,
            "showPoints": "never",
        }
        result["options"] = {
            "legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
            "tooltip": {"mode": "multi", "sort": "desc"},
        }
    elif kind == "logs":
        result["options"] = {
            "dedupStrategy": "none",
            "enableLogDetails": True,
            "prettifyLogMessage": True,
            "showCommonLabels": False,
            "showLabels": False,
            "showTime": True,
            "sortOrder": "Descending",
            "wrapLogMessage": True,
        }
    elif kind == "table":
        result["options"] = {"showHeader": True}
        if target["datasource"]["type"] == "tempo":
            result["fieldConfig"]["defaults"]["links"] = [
                {
                    "title": "Open trace waterfall",
                    "url": "/d/monsoon-traces/monsoon-traces?var-traceId=${__data.fields.traceID}&from=${__from}&to=${__to}",
                    "targetBlank": False,
                }
            ]
    elif kind == "traces":
        # Keep the timeline dense and scannable in the provisioned dashboard.
        # The header remains visible so users can still change the trace view
        # without adding a second control panel around the waterfall.
        result["options"] = {
            "showHeader": True,
            "showTraceTimeline": True,
            "spanSort": "duration",
        }
    elif kind == "text":
        result["options"] = {
            "mode": "markdown",
            "content": description,
        }
    return result


def variables(include_loki=False, include_tempo=False, trace_id=False, default_trace_id=""):
    listing = [
        {
            "type": "datasource",
            "name": "ds_prometheus",
            "label": "Prometheus",
            "query": "prometheus",
            "refresh": 1,
            "current": {},
        },
    ]
    if include_loki:
        listing.append(
            {
                "type": "datasource",
                "name": "ds_loki",
                "label": "Loki",
                "query": "loki",
                "refresh": 1,
                "current": {},
            }
        )
    if include_tempo:
        listing.append(
            {
                "type": "datasource",
                "name": "ds_tempo",
                "label": "Tempo",
                "query": "tempo",
                "refresh": 1,
                "current": {},
            }
        )
    listing.extend(
        [
            {
                "type": "query",
                "name": "environment",
                "label": "Environment",
                "datasource": ds("prometheus", "ds_prometheus"),
                "query": f"label_values({METRIC}, environment)",
                "refresh": 1,
                "sort": 1,
                "current": {"text": "local", "value": "local"},
                "definition": f"label_values({METRIC}, environment)",
                "hide": 0,
                "includeAll": True,
                "allValue": ".*",
                "multi": False,
                "options": [],
                "regex": "",
            },
            {
                "type": "query",
                "name": "service",
                "label": "Service",
                "datasource": ds("prometheus", "ds_prometheus"),
                "query": f"label_values({METRIC}{{environment=~\"$environment\"}}, service_name)",
                "refresh": 1,
                "sort": 1,
                "current": {"text": "All", "value": ".*"},
                "definition": f"label_values({METRIC}, service_name)",
                "hide": 0,
                "includeAll": True,
                "allValue": ".*",
                "multi": True,
                "options": [],
                "regex": "",
            },
            {
                "type": "query",
                "name": "instance",
                "label": "Scrape instance",
                "datasource": ds("prometheus", "ds_prometheus"),
                "query": f"label_values({METRIC}{{environment=~\"$environment\"}}, instance)",
                "refresh": 1,
                "sort": 1,
                "current": {"text": "All", "value": ".*"},
                "definition": f"label_values({METRIC}, instance)",
                "hide": 0,
                "includeAll": True,
                "allValue": ".*",
                "multi": True,
                "options": [],
                "regex": "",
            },
        ]
    )
    if trace_id:
        listing.append(
            {
                "type": "textbox",
                "name": "traceId",
                "label": "Trace ID",
                "query": "",
                "current": {"text": default_trace_id, "value": default_trace_id},
                "hide": 0,
                "skipUrlSync": False,
            }
        )
    return {"list": listing}


def base(title, uid, description, variables_, panels):
    return {
        "id": None,
        "uid": uid,
        "title": title,
        "description": description,
        "tags": ["localkart", "monsoon-meltdown", "observability"],
        "timezone": "browser",
        "schemaVersion": 39,
        "version": 1,
        "editable": True,
        "refresh": "30s",
        "time": {"from": "now-1h", "to": "now"},
        "graphTooltip": 1,
        "links": [
            {
                "title": "LocalKart dashboards",
                "type": "dashboards",
                "tags": ["localkart"],
                "includeVars": True,
                "keepTime": True,
                "targetBlank": False,
            }
        ],
        "annotations": {
            "list": [
                {
                    "builtIn": 1,
                    "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                    "enable": True,
                    "hide": True,
                    "iconColor": "rgba(0, 211, 255, 1)",
                    "name": "Annotations & Alerts",
                    "type": "dashboard",
                }
            ]
        },
        "templating": variables_,
        "panels": panels,
    }


def metric_selector(extra=""):
    suffix = f",{extra}" if extra else ""
    return (
        f'{{environment=~"$environment",service_name=~"$service",'
        f'instance=~"$instance",span_kind="SPAN_KIND_SERVER"{suffix}}}'
    )


def build():
    server = metric_selector()
    all_calls = f"sum(rate({METRIC}{server}[5m]))"
    error_selector = metric_selector('status_code="STATUS_CODE_ERROR"')
    errors = f"sum(rate({METRIC}{error_selector}[5m]))"
    error_pct = f"100 * ({errors} or vector(0)) / clamp_min({all_calls}, 0.001)"
    place_order = (
        '{environment=~"$environment",service_name="checkoutservice",'
        'instance=~"$instance",span_kind="SPAN_KIND_SERVER",'
        'span_name=~".*PlaceOrder.*"}'
    )
    place_order_total_1h = f"sum(rate({METRIC}{place_order}[1h]))"
    place_order_errors_1h = (
        f'sum(rate({METRIC}{{environment=~"$environment",'
        'service_name="checkoutservice",instance=~"$instance",'
        'span_kind="SPAN_KIND_SERVER",span_name=~".*PlaceOrder.*",'
        'status_code="STATUS_CODE_ERROR"}[1h]))'
    )
    checkout_error_ratio_1h = (
        f"({place_order_errors_1h} or vector(0)) / "
        f"clamp_min({place_order_total_1h}, 0.001)"
    )
    checkout_availability_1h = f"100 * (1 - {checkout_error_ratio_1h})"
    checkout_budget_remaining_1h = (
        f"100 * clamp_min(0.01 - {checkout_error_ratio_1h}, 0) / 0.01"
    )
    payment_error_pct = (
        '100 * (sum(rate(traces_span_metrics_calls_total{'
        'environment=~"$environment",service_name="paymentservice",'
        'instance=~"$instance",span_kind="SPAN_KIND_SERVER",'
        'status_code="STATUS_CODE_ERROR"}[5m])) or vector(0)) / '
        'clamp_min(sum(rate(traces_span_metrics_calls_total{'
        'environment=~"$environment",service_name="paymentservice",'
        'instance=~"$instance",span_kind="SPAN_KIND_SERVER"}[5m])), 0.001)'
    )
    p95 = (
        f"histogram_quantile(0.95, sum by (le) "
        f"(rate({DURATION}{server}[5m])))"
    )
    checkout_p95 = (
        'histogram_quantile(0.95, sum by (le) (rate('
        'traces_span_metrics_duration_milliseconds_bucket{'
        'environment=~"$environment",service_name="checkoutservice",'
        'instance=~"$instance",span_kind="SPAN_KIND_SERVER",'
        'span_name=~".*PlaceOrder.*"}[5m])))'
    )
    app_log_selector = (
        '{environment=~"$environment",job="docker"}'
        ' | service_name=~"$service"'
        ' | service_name!~"alloy|otel-collector|prometheus|loki|tempo|grafana"'
    )
    error_logs = f'{app_log_selector} | json | severity=~"error|fatal|warn|warning"'
    pipeline_log_selector = (
        '{service_name=~"alloy|otel-collector|prometheus|loki|tempo|grafana",'
        'environment=~"$environment",job="docker"}'
    )

    overview = [
        panel(1, "Checkout availability · RPC proxy · 1h", "stat", 0, 0, 4, 4,
              prometheus(checkout_availability_1h, instant=True), "percent",
              "Successful PlaceOrder server spans / all PlaceOrder server spans over 1h; not an authoritative confirmed-order SLI."),
        panel(2, "1h error budget remaining · 99% target", "stat", 4, 0, 4, 4,
              prometheus(checkout_budget_remaining_1h, instant=True), "percent",
              "Rolling one-hour proxy budget against a 99% PlaceOrder RPC availability objective. This is not a 30-day budget."),
        panel(3, "Server request rate · req/s", "stat", 8, 0, 4, 4,
              prometheus(all_calls, instant=True), "reqps",
              "Server-side request rate derived from OTel spans."),
        panel(4, "Checkout PlaceOrder p95 · ms", "stat", 12, 0, 4, 4,
              prometheus(checkout_p95, instant=True), "ms",
              "PlaceOrder server-span p95; 2s warning threshold."),
        panel(5, "Payment server errors · %", "stat", 16, 0, 4, 4,
              prometheus(payment_error_pct, instant=True), "percent",
              "Payment server-span error ratio; includes processor failures."),
        panel(6, "Redis memory · % of max", "stat", 20, 0, 4, 4,
              prometheus("100 * redis_memory_used_bytes / clamp_min(redis_memory_max_bytes, 1)", instant=True),
              "percent", "Redis cache memory utilization (requires the bundled Redis exporter)."),
        panel(7, "Request rate by service", "timeseries", 0, 4, 12, 8,
              prometheus(
                  f'sum by (service_name) (rate({METRIC}{{environment=~"$environment",instance=~"$instance",span_kind="SPAN_KIND_SERVER"}}[5m]))',
                  "{{service_name}}",
              ),
              "reqps", "RED — request rate per service."),
        panel(8, "p95 request duration · ms", "timeseries", 12, 4, 12, 8,
              prometheus(
                  f'histogram_quantile(0.95, sum by (le, service_name) (rate({DURATION}{{environment=~"$environment",service_name=~"$service",instance=~"$instance",span_kind="SPAN_KIND_SERVER"}}[5m])))',
                  "{{service_name}}",
              ),
              "ms", "RED — server span p95 latency per selected service."),
        panel(9, "Warnings & errors · lines/min", "timeseries", 0, 12, 8, 7,
              loki(f"sum(count_over_time({error_logs} [1m]))"),
              "short", "Structured warning/error logs from application containers."),
        panel(10, "Checkout signals · errors and business markers", "logs", 8, 12, 8, 7,
              loki('{service_name="checkoutservice",environment=~"$environment",job="docker"} | json | severity=~"error|warning|warn"'),
              "short", "Includes payment retries and the INR total mismatch warning; log labels retain trace_id for correlation."),
        panel(11, "Failed traces", "table", 16, 12, 8, 7,
              tempo('{ resource.service.name =~ "${service:regex}" && status = error }'),
              "short", "Select a trace to inspect the cross-service waterfall."),
        panel(
            12,
            "Business and resource-metric coverage",
            "text",
            0,
            19,
            24,
            5,
            prometheus("vector(1)", instant=True),
            "short",
            "**Business SLI caveat:** `PlaceOrder` RPC availability is only a proxy; HTTP 200 and successful RPCs can still hide a wrong order total. The 99% target and 1h budget are illustrative/rolling, not a durable 30-day SLO (Prometheus retention is 8h). **Still missing:** terminal order/value metrics and container CPU/RSS. **Memory leak:** enable the optional profiling profile and inspect productcatalogservice heap profiles in [Pyroscope](http://localhost:4040).",
        ),
    ]
    # A text panel does not execute a data query.
    overview[-1]["targets"] = []

    red = [
        panel(1, "Request rate · req/s", "stat", 0, 0, 6, 4,
              prometheus(all_calls, instant=True), "reqps", "All server spans in the current selector."),
        panel(2, "Error rate · %", "stat", 6, 0, 6, 4,
              prometheus(error_pct, instant=True), "percent", "Server spans with OTel error status."),
        panel(3, "p95 duration · ms", "stat", 12, 0, 6, 4,
              prometheus(p95, instant=True), "ms", "Server span duration p95."),
        panel(4, "p99 duration · ms", "stat", 18, 0, 6, 4,
              prometheus(
                  f"histogram_quantile(0.99, sum by (le) (rate({DURATION}{server}[5m])))",
                  instant=True,
              ),
              "ms", "Server span duration p99."),
        panel(5, "Request rate by service", "timeseries", 0, 4, 12, 8,
              prometheus(
                  f'sum by (service_name) (rate({METRIC}{{environment=~"$environment",instance=~"$instance",span_kind="SPAN_KIND_SERVER"}}[5m]))',
                  "{{service_name}}",
              ),
              "reqps", "Rate."),
        panel(6, "Error ratio by service · %", "timeseries", 12, 4, 12, 8,
              prometheus(
                  f'100 * (sum by (service_name) (rate({METRIC}{{environment=~"$environment",instance=~"$instance",span_kind="SPAN_KIND_SERVER",status_code="STATUS_CODE_ERROR"}}[5m])) or vector(0)) / clamp_min(sum by (service_name) (rate({METRIC}{{environment=~"$environment",instance=~"$instance",span_kind="SPAN_KIND_SERVER"}}[5m])), 0.001)',
                  "{{service_name}}",
              ),
              "percent", "Errors."),
        panel(7, "p95 latency by operation · ms", "timeseries", 0, 12, 12, 8,
              prometheus(
                  f"histogram_quantile(0.95, sum by (le, span_name) (rate({DURATION}{server}[5m])))",
                  "{{span_name}}",
              ),
              "ms", "Duration by operation for the selected service."),
        panel(8, "Redis cache saturation · %", "timeseries", 12, 12, 12, 8,
              prometheus("100 * redis_memory_used_bytes / clamp_min(redis_memory_max_bytes, 1)", "Redis memory"),
              "percent", "USE — Redis memory used versus configured maxmemory."),
        panel(9, "Redis evictions · keys/s", "timeseries", 0, 20, 12, 7,
              prometheus('rate(redis_evicted_keys_total{environment=~"$environment"}[5m])', "evictions/s"),
              "ops", "A rising eviction rate can signal cache pressure."),
        panel(10, "Resource-metric gap", "text", 12, 20, 12, 7,
              prometheus("vector(1)", instant=True), "short",
              "**Still needed for full USE:** container CPU and memory by service, Go heap/goroutine metrics, and Redis connection/command latency panels. This stack currently has no cAdvisor/node exporter and app runtimes do not export runtime metrics."),
    ]
    red[-1]["targets"] = []

    logs = [
        panel(1, "Error log volume · lines/min", "timeseries", 0, 0, 12, 8,
              loki(f"sum(count_over_time({error_logs} [1m]))"), "short",
              "Uses structured `severity` fields; malformed/non-JSON lines are omitted."),
        panel(2, "Top fault markers · last 5m", "table", 12, 0, 12, 8,
              loki(
                  f'topk(8, sum by (fault) (count_over_time({app_log_selector} | json | severity=~"error|warning|warn|fatal" | fault!="" [5m])))',
                  instant=True,
              ),
              "short", "Examples include payment processor failures, retries, and checkout total mismatch."),
        panel(3, "Structured service logs", "logs", 0, 8, 24, 12,
              loki(f'{app_log_selector} | json'),
              "short", "Expand log details to inspect trace_id/span_id; use those IDs in the Traces dashboard."),
        panel(4, "Telemetry pipeline warnings", "logs", 0, 20, 24, 8,
              loki(f'{pipeline_log_selector} |~ "(?i)warn|error|retry|dropping data"'),
              "short", "Collector/exporter and backend warnings (for example, failed Tempo exports). Check these before trusting empty trace panels."),
    ]

    traces = [
        panel(1, "Failed traces", "table", 0, 0, 12, 8,
              tempo('{ resource.service.name =~ "${service:regex}" && status = error }'),
              "short", "TraceQL search for failed traces in the selected service."),
        panel(2, "Slow traces · > 2s", "table", 12, 0, 12, 8,
              tempo('{ resource.service.name =~ "${service:regex}" && duration > 2s }'),
              "short", "Use this table to find slow spans before examining the waterfall."),
        panel(3, "Checkout request trace · $traceId", "traces", 0, 8, 24, 12,
              {
                  "refId": "A",
                  "datasource": ds("tempo", "ds_tempo"),
                  "query": "$traceId",
                  # Keep "traceql" so Grafana's Tempo datasource detects the hex-only
                  # trace ID in its frontend and rewrites it to a traceId request.
                  # A raw "traceId" target is ignored by that frontend pipeline.
                  "queryType": "traceql",
              },
              "short", "Cross-service execution timeline with duration-sorted spans. Select a trace above or paste a trace ID from Loki logs."),
    ]

    return [
        ("01-monsoon-overview.json", base(
            "Monsoon Meltdown — LocalKart Overview",
            "monsoon-overview",
            "Unified war-room view: checkout RPC SLI proxy, OTel RED, Redis cache saturation, correlated Loki logs, Tempo traces, and profiling guidance.",
            variables(True, True),
            overview,
        )),
        ("02-monsoon-metrics.json", base(
            "Monsoon Meltdown — LocalKart Metrics",
            "monsoon-metrics",
            "RED service metrics plus the Redis USE signal actually exported by this stack.",
            variables(),
            red,
        )),
        ("03-monsoon-logs.json", base(
            "Monsoon Meltdown — LocalKart Logs",
            "monsoon-logs",
            "Structured container logs, error trends, and known checkout/payment fault markers.",
            variables(True),
            logs,
        )),
        ("04-monsoon-traces.json", base(
            "Monsoon Meltdown — LocalKart Traces",
            "monsoon-traces",
            "Failed and slow distributed traces with a trace-ID waterfall.",
            variables(False, True, True, DEFAULT_TRACE_ID),
            traces,
        )),
    ]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # The hack workspace keeps its original four JSONs beside LocalKart.
    # Keep those import files in sync when this generator is run there.
    workspace = ROOT.parent.parent
    for filename, dashboard in build():
        contents = json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"
        (OUT / filename).write_text(contents, encoding="utf-8")
        # The hack workspace keeps its original four JSONs beside LocalKart.
        # Keep those import files in sync when this generator is run there.
        legacy = workspace / filename
        if legacy.exists():
            legacy.write_text(contents, encoding="utf-8")
    print(f"Wrote {len(build())} dashboards to {OUT}")


if __name__ == "__main__":
    main()
