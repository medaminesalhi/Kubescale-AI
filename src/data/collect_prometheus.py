
import time
import json
from pathlib import Path

import pandas as pd
import requests


PROMETHEUS_URL = "http://127.0.0.1:9090"

OUTPUT_DIR = Path("data/raw/kubernetes")

STEP = 60
HISTORY_HOURS = 72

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


def query_range(expression, start, end):

    response = requests.get(
        f"{PROMETHEUS_URL}/api/v1/query_range",
        params={
            "query": expression,
            "start": start,
            "end": end,
            "step": STEP,
        },
        timeout=120,
    )

    response.raise_for_status()

    payload = response.json()

    if payload["status"] != "success":
        raise RuntimeError(payload)

    results = payload["data"]["result"]

    if not results:
        return pd.Series(dtype="float64")

    if len(results) != 1:
        raise ValueError("Expected one aggregated series")

    values = results[0]["values"]

    return pd.Series(
        data=[float(value) for _, value in values],
        index=pd.to_datetime(
            [timestamp for timestamp, _ in values],
            unit="s",
            utc=True,
        ),
    )


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    end = int(time.time()) // STEP * STEP
    start = end - HISTORY_HOURS * 3600

    index = pd.date_range(
        start=pd.to_datetime(start, unit="s", utc=True),
        end=pd.to_datetime(end, unit="s", utc=True),
        freq=f"{STEP}s",
    )

    dataset = pd.DataFrame(index=index)

    for name, expression in QUERIES.items():

        print(f"Collecting {name}...")

        dataset[name] = query_range(
            expression, start, end
        )

        print(
            "Available observations:",
            dataset[name].notna().sum(),
        )

    dataset = dataset.replace(
        [float("inf"), -float("inf")],
        float("nan"),
    )

    dataset.index.name = "timestamp"

    if dataset["cpu_millicores"].notna().sum() == 0:
        raise RuntimeError("No workload CPU data found")

    tag = pd.Timestamp(end, unit="s", tz="UTC").strftime(
        "%Y%m%dT%H%M%SZ"
    )

    output = OUTPUT_DIR / f"telemetry_{tag}.parquet"

    dataset.reset_index().to_parquet(
        output,
        index=False,
    )

    metadata = {
        "start": index[0].isoformat(),
        "end": index[-1].isoformat(),
        "step_seconds": STEP,
        "queries": QUERIES,
        "rows": len(dataset),
    }

    output.with_suffix(".json").write_text(
        json.dumps(metadata, indent=2)
    )

    print("\nDataset saved:", output)

    print("\nDataset summary:")
    print(dataset.describe())

    print("\nMissing values:")
    print(dataset.isna().sum())


if __name__ == "__main__":
    main()
