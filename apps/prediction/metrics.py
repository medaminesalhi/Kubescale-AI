from prometheus_client import Counter, Histogram


PREDICTION_REQUESTS = Counter(
    "kubescale_prediction_requests_total",
    "Total prediction HTTP requests",
    ["status"],
)


REQUEST_DURATION = Histogram(
    "kubescale_prediction_request_duration_seconds",
    "Total prediction request processing duration",
    buckets=(
        0.005, 0.01, 0.025, 0.05,
        0.1, 0.25, 0.5, 1, 2, 5,
    ),
)


INFERENCE_DURATION = Histogram(
    "kubescale_model_inference_duration_seconds",
    "Model inference duration",
    buckets=(
        0.005, 0.01, 0.025, 0.05,
        0.1, 0.25, 0.5, 1, 2, 5,
    ),
)