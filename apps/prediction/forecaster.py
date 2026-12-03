
import json
import logging
import math
import os
import time

from urllib.parse import urlencode
from urllib.request import Request, urlopen

from prometheus_client import (
    CollectorRegistry,
    start_http_server,
)

from prometheus_client.core import GaugeMetricFamily


# ==========================================
# Configuration
# ==========================================

PROMETHEUS_URL = os.getenv(
    "PROMETHEUS_URL",
    "http://kubescale-monitoring-prometheus.monitoring.svc.cluster.local:9090",
).rstrip("/")

PREDICTION_URL = os.getenv(
    "PREDICTION_URL",
    "http://127.0.0.1:8001",
).rstrip("/")

METRICS_PORT = int(
    os.getenv("FORECASTER_PORT", "8002")
)

MODEL_NAME = "kubescale-kubernetes-cpu-forecaster"

INTERVAL = 60
HORIZON_MINUTES = 5
MAX_AGE_SECONDS = 120
HISTORY_MINUTES = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger("kubescale-forecaster")


# ==========================================
# Prometheus queries
# ==========================================

CONTAINER = (
    'namespace="workloads",'
    'pod=~"kubescale-workload-.*",'
    'container!="",container!="POD"'
)

SERVICE = (
    'namespace="workloads",'
    'service="kubescale-workload"'
)

QUERIES = {
    "cpu_millicores": (
        "1000 * sum(rate("
        f"container_cpu_usage_seconds_total{{{CONTAINER}}}[2m]"
        "))"
    ),

    "memory_mib": (
        "sum("
        f"container_memory_working_set_bytes{{{CONTAINER}}}"
        ") / 1048576"
    ),

    "requests_per_second": (
        "sum(rate("
        f"kubescale_compute_requests_total{{{SERVICE}}}[2m]"
        "))"
    ),

    "replicas": (
        'sum(kube_deployment_status_replicas_available{'
        'namespace="workloads",'
        'deployment="kubescale-workload"})'
    ),

    "cpu_throttling_percent": (
        "100 * sum(rate("
        f"container_cpu_cfs_throttled_periods_total{{{CONTAINER}}}[2m]"
        ")) / sum(rate("
        f"container_cpu_cfs_periods_total{{{CONTAINER}}}[2m]"
        "))"
    ),
}


# ==========================================
# HTTP client
# ==========================================

def request_json(url, params=None, payload=None):

    if params:
        url += "?" + urlencode(params)

    data = None
    headers = {}

    if payload is not None:

        data = json.dumps(
            payload,
            allow_nan=False,
        ).encode("utf-8")

        headers["Content-Type"] = "application/json"

    request = Request(
        url,
        data=data,
        headers=headers,
    )

    with urlopen(request, timeout=5) as response:

        return json.load(response)


# ==========================================
# Collect historical observations
# ==========================================

def query_history(expression, end):

    start = end - HISTORY_MINUTES * INTERVAL

    expected = list(
        range(start, end + 1, INTERVAL)
    )

    payload = request_json(
        f"{PROMETHEUS_URL}/api/v1/query_range",
        params={
            "query": expression,
            "start": start,
            "end": end,
            "step": INTERVAL,
            "lookback_delta": "60s",
        },
    )

    if payload["status"] != "success":
        raise RuntimeError("Prometheus query failed")

    results = payload["data"]["result"]

    if len(results) != 1:
        raise ValueError(
            "Expected one aggregated metric series"
        )

    samples = {
        float(timestamp): float(value)
        for timestamp, value in results[0]["values"]
    }

    if any(ts not in samples for ts in expected):
        raise ValueError("Incomplete metric history")

    values = [
        samples[ts]
        for ts in expected
    ]

    if not all(
        math.isfinite(value) and value >= 0
        for value in values
    ):
        raise ValueError("Invalid metric values")

    return values


# ==========================================
# Real-time feature engineering
# ==========================================

def build_features(history):

    features = {}

    for name in QUERIES:

        values = history[name]

        if len(values) != HISTORY_MINUTES + 1:
            raise ValueError("Invalid history length")

        if not all(
            math.isfinite(v) and v >= 0
            for v in values
        ):
            raise ValueError("Invalid feature history")

        features[name] = float(values[-1])

    if min(history["replicas"]) <= 0:
        raise ValueError("No available workload replicas")

    if max(history["cpu_throttling_percent"]) > 100:
        raise ValueError("Invalid throttling percentage")

    # Same lag and rolling features as training.

    for column in [
        "cpu_millicores",
        "requests_per_second",
    ]:

        values = history[column]

        for lag in [1, 5, 10]:

            features[f"{column}_lag_{lag}"] = float(
                values[-lag - 1]
            )

        for window in [3, 5]:

            features[
                f"{column}_rolling_mean_{window}"
            ] = float(
                sum(values[-window:]) / window
            )

    return features


# ==========================================
# Generate one prediction
# ==========================================

def forecast_once(end):

    history = {
        name: query_history(expression, end)
        for name, expression in QUERIES.items()
    }

    features = build_features(history)

    info = request_json(
        f"{PREDICTION_URL}/model"
    )

    if (
        info["model_name"] != MODEL_NAME
        or info["unit"] != "millicores"
        or info["horizon_minutes"] != HORIZON_MINUTES
        or len(info["features"]) != len(features)
        or set(info["features"]) != set(features)
    ):
        raise ValueError("Incompatible prediction model")

    ordered_features = {
        name: features[name]
        for name in info["features"]
    }

    result = request_json(
        f"{PREDICTION_URL}/predict",
        payload={
            "features": ordered_features,
        },
    )

    if (
        result["model_name"] != MODEL_NAME
        or result["unit"] != "millicores"
        or result["horizon_minutes"] != HORIZON_MINUTES
        or result["model_version"] != info["model_version"]
    ):
        raise ValueError("Invalid prediction contract")

    predicted_cpu = float(
        result["predicted_cpu"]
    )

    if not math.isfinite(predicted_cpu) or predicted_cpu < 0:
        raise ValueError("Invalid CPU prediction")

    if not 0 <= time.time() - end <= MAX_AGE_SECONDS:
        raise ValueError("Stale forecast")

    # Convert millicores to CPU cores for Kubernetes.

    predicted_cores = predicted_cpu / 1000

    logger.info(
        "Current CPU: %.2fm | Predicted CPU: %.2fm | "
        "Model version: %s",
        features["cpu_millicores"],
        predicted_cpu,
        result["model_version"],
    )

    return predicted_cores, end


# ==========================================
# Prometheus exporter
# ==========================================

class ForecastCollector:

    def __init__(self):

        self.snapshot = None

    def collect(self):

        snapshot = self.snapshot

        valid = (
            snapshot is not None
            and 0 <= time.time() - snapshot[1]
            <= MAX_AGE_SECONDS
        )

        yield GaugeMetricFamily(
            "kubescale_forecast_valid",
            "Whether a recent valid forecast is available",
            value=float(valid),
        )

        if valid:

            cpu_cores, timestamp = snapshot

            yield GaugeMetricFamily(
                "kubescale_predicted_cpu_cores",
                "Predicted total workload CPU in five minutes",
                value=cpu_cores,
            )

            yield GaugeMetricFamily(
                "kubescale_forecast_timestamp_seconds",
                "Source observation timestamp of forecast",
                value=timestamp,
            )

            yield GaugeMetricFamily(
                "kubescale_forecast_target_timestamp_seconds",
                "Target timestamp of forecast",
                value=timestamp + HORIZON_MINUTES * 60,
            )


# ==========================================
# Execute one cycle
# ==========================================

def run_cycle(collector):

    end = int(time.time() // INTERVAL) * INTERVAL

    try:

        collector.snapshot = forecast_once(end)

    except Exception as exc:

        collector.snapshot = None

        logger.warning(
            "Forecast unavailable: %s",
            exc,
        )


# ==========================================
# Main loop
# ==========================================

def main():

    collector = ForecastCollector()

    registry = CollectorRegistry()

    registry.register(collector)

    start_http_server(
        METRICS_PORT,
        addr="0.0.0.0",
        registry=registry,
    )

    logger.info(
        "Forecaster started on port %s",
        METRICS_PORT,
    )

    while True:

        started = time.monotonic()

        run_cycle(collector)

        elapsed = time.monotonic() - started

        time.sleep(
            max(1, INTERVAL - elapsed)
        )


if __name__ == "__main__":
    main()
