import os
import socket
import time

from fastapi import FastAPI, Query, Response

from prometheus_client import (
    Counter,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
)


app = FastAPI(
    title="KubeScale AI Workload",
    version="0.1.0",
    description="Benchmark application for predictive autoscaling",
)


# =====================================
# PROMETHEUS METRICS
# =====================================

REQUEST_COUNT = Counter(
    "kubescale_compute_requests_total",
    "Number of completed compute requests",
)

REQUEST_DURATION = Histogram(
    "kubescale_compute_duration_seconds",
    "Duration of compute operations",
)


# =====================================
# APPLICATION ENDPOINTS
# =====================================

@app.get("/")
def home():
    return {
        "application": "KubeScale AI Workload",
        "version": "0.1.0",
        "hostname": socket.gethostname(),
        "status": "running",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/compute")
def compute(
    iterations: int = Query(
        default=250000,
        ge=1000,
        le=2000000,
    )
):
    start_time = time.perf_counter()

    result = 1

    # Generate CPU-intensive calculations
    for _ in range(iterations):
        result = (
            result * 1664525 + 1013904223
        ) & 0xFFFFFFFF

    duration = time.perf_counter() - start_time

    # Record application metrics
    REQUEST_COUNT.inc()
    REQUEST_DURATION.observe(duration)

    return {
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
        "iterations": iterations,
        "result": result,
        "duration_seconds": duration,
    }


@app.get("/metrics")
def metrics():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )