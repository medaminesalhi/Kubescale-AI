
import json
from pathlib import Path


OUTPUT = Path(__file__).resolve().parent

DATASOURCE = {
    "type": "prometheus",
    "uid": "prometheus",
}


# ==========================================
# Prometheus metric selectors
# ==========================================

WORKLOAD = 'namespace="workloads",pod=~"kubescale-workload-.*"'

PREDICTION = 'namespace="ml-serving",pod=~"kubescale-prediction-.*"'

WORKLOAD_CONTAINER = (
    WORKLOAD + ',container!="",container!="POD"'
)

PREDICTION_CONTAINER = (
    PREDICTION + ',container!="",container!="POD"'
)

W = 'namespace="workloads",service="kubescale-workload"'

P = 'namespace="ml-serving",service="kubescale-prediction"'


# ==========================================
# PromQL query helpers
# ==========================================

def rate_sum(metric, selector):

    return f"sum(rate({metric}{{{selector}}}[5m]))"


def cpu_query(selector):

    return (
        "1000 * "
        + rate_sum(
            "container_cpu_usage_seconds_total",
            selector,
        )
    )


def memory_query(selector):

    return (
        "sum(container_memory_working_set_bytes"
        f"{{{selector}}}) / 1048576"
    )


def latency_query(metric, selector, quantile=0.95):

    return (
        f"1000 * histogram_quantile({quantile}, "
        f"sum by (le) (rate({metric}_bucket"
        f"{{{selector}}}[5m])))"
    )


# ==========================================
# Grafana panel generator
# ==========================================

def panel(panel_id, title, queries, unit="short"):

    targets = []

    for index, (expression, legend) in enumerate(queries):

        targets.append({
            "refId": chr(65 + index),
            "expr": expression,
            "legendFormat": legend,
            "datasource": DATASOURCE,
            "range": True,
        })

    return {
        "id": panel_id,
        "title": title,
        "type": "timeseries",
        "datasource": DATASOURCE,
        "gridPos": {
            "x": ((panel_id - 1) % 2) * 12,
            "y": ((panel_id - 1) // 2) * 8,
            "w": 12,
            "h": 8,
        },
        "targets": targets,
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "min": 0,
                "color": {
                    "mode": "palette-classic"
                },
                "custom": {
                    "drawStyle": "line",
                    "lineWidth": 2,
                    "fillOpacity": 12,
                    "showPoints": "never",
                    "spanNulls": False,
                },
            },
            "overrides": [],
        },
        "options": {
            "legend": {
                "displayMode": "list",
                "placement": "bottom",
                "showLegend": True,
            },
            "tooltip": {
                "mode": "multi",
            },
        },
    }


# ==========================================
# Workload dashboard
# ==========================================

workload_panels = [

    panel(
        1,
        "Total CPU consumption",
        [(cpu_query(WORKLOAD_CONTAINER), "CPU")],
        "suffix:mCPU",
    ),

    panel(
        2,
        "Total memory consumption",
        [(memory_query(WORKLOAD_CONTAINER), "Memory")],
        "suffix:MiB",
    ),

    panel(
        3,
        "Available and desired replicas",
        [
            (
                'kube_deployment_status_replicas_available'
                '{namespace="workloads",'
                'deployment="kubescale-workload"}',
                "Available",
            ),
            (
                'kube_deployment_spec_replicas'
                '{namespace="workloads",'
                'deployment="kubescale-workload"}',
                "Desired",
            ),
        ],
    ),

    panel(
        4,
        "Compute request rate",
        [
            (
                rate_sum(
                    "kubescale_compute_requests_total", W
                ),
                "Requests/sec",
            )
        ],
        "suffix:req/s",
    ),

    panel(
        5,
        "Application latency",
        [
            (
                latency_query(
                    "kubescale_compute_duration_seconds",
                    W,
                    0.95,
                ),
                "P95",
            ),
            (
                latency_query(
                    "kubescale_compute_duration_seconds",
                    W,
                    0.99,
                ),
                "P99",
            ),
        ],
        "ms",
    ),

    panel(
        6,
        "CPU throttled periods",
        [
            (
                "100 * "
                + rate_sum(
                    "container_cpu_cfs_throttled_periods_total",
                    WORKLOAD_CONTAINER,
                )
                + " / "
                + rate_sum(
                    "container_cpu_cfs_periods_total",
                    WORKLOAD_CONTAINER,
                ),
                "Throttled periods",
            )
        ],
        "percent",
    ),
]


# ==========================================
# Prediction dashboard
# ==========================================

prediction_panels = [

    panel(
        1,
        "Prediction requests per second",
        [
            (
                rate_sum(
                    "kubescale_prediction_requests_total", P
                ),
                "Requests/sec",
            )
        ],
        "suffix:req/s",
    ),

    panel(
        2,
        "Inference latency",
        [
            (
                latency_query(
                    "kubescale_model_inference_duration_seconds",
                    P,
                    0.95,
                ),
                "P95 inference",
            ),
            (
                latency_query(
                    "kubescale_model_inference_duration_seconds",
                    P,
                    0.99,
                ),
                "P99 inference",
            ),
        ],
        "ms",
    ),

    panel(
        3,
        "HTTP responses by status",
        [
            (
                "sum by (status) "
                "(rate(kubescale_prediction_requests_total"
                f"{{{P}}}[5m]))",
                "HTTP {{status}}",
            )
        ],
        "suffix:req/s",
    ),

    panel(
        4,
        "API request latency",
        [
            (
                latency_query(
                    "kubescale_prediction_request_duration_seconds",
                    P,
                ),
                "P95 API latency",
            )
        ],
        "ms",
    ),

    panel(
        5,
        "Prediction Service CPU",
        [(cpu_query(PREDICTION_CONTAINER), "CPU")],
        "suffix:mCPU",
    ),

    panel(
        6,
        "Prediction Service memory",
        [
            (
                memory_query(PREDICTION_CONTAINER),
                "Memory",
            )
        ],
        "suffix:MiB",
    ),

    panel(
        7,
        "Prometheus scrape health",
        [
            (
                f"up{{{P}}}",
                "{{pod}}",
            )
        ],
    ),

    panel(
        8,
        "Average inference latency",
        [
            (
                "1000 * "
                + rate_sum(
                    "kubescale_model_inference_duration_seconds_sum",
                    P,
                )
                + " / "
                + rate_sum(
                    "kubescale_model_inference_duration_seconds_count",
                    P,
                ),
                "Average inference",
            )
        ],
        "ms",
    ),
]


# ==========================================
# Dashboard definitions
# ==========================================

def dashboard(uid, title, panels):

    return {
        "uid": uid,
        "title": title,
        "tags": ["kubescale-ai", "mlops"],
        "schemaVersion": 41,
        "editable": True,
        "refresh": "30s",
        "timezone": "browser",
        "time": {
            "from": "now-1h",
            "to": "now",
        },
        "panels": panels,
        "version": 1,
    }


dashboards = {
    "kubescale-workload": dashboard(
        "kubescale-workload",
        "KubeScale AI - Workload Monitoring",
        workload_panels,
    ),
    "kubescale-prediction": dashboard(
        "kubescale-prediction",
        "KubeScale AI - Prediction Monitoring",
        prediction_panels,
    ),
}


# ==========================================
# Kubernetes ConfigMaps
# ==========================================

configmaps = []

for name, definition in dashboards.items():

    configmaps.append({
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": f"{name}-dashboard",
            "namespace": "monitoring",
            "labels": {
                "grafana_dashboard": "1",
            },
        },
        "data": {
            f"{name}.json": json.dumps(
                definition,
                indent=2,
            ),
        },
    })


manifest = {
    "apiVersion": "v1",
    "kind": "List",
    "items": configmaps,
}


output_file = OUTPUT / "dashboards.json"

output_file.write_text(
    json.dumps(manifest, indent=2) + "\n",
    encoding="utf-8",
)

print(f"Generated: {output_file}")

print(f"Dashboards: {len(dashboards)}")

print(
    "Total panels:",
    len(workload_panels) + len(prediction_panels),
)
