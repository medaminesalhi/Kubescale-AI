
import os
from contextlib import asynccontextmanager
from time import perf_counter

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, FiniteFloat

from prometheus_client import (
    generate_latest,
    CONTENT_TYPE_LATEST,
)

from apps.prediction.metrics import (
    PREDICTION_REQUESTS,
    REQUEST_DURATION,
    INFERENCE_DURATION,
)


# ==================================================
# Configuration
# ==================================================

TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI",
    "http://192.168.56.10:5000",
)

MODEL_NAME = os.getenv(
    "MODEL_NAME",
    "kubescale-alibaba-cpu-forecaster",
)

MODEL_ALIAS = os.getenv(
    "MODEL_ALIAS",
    "champion",
)


# ==================================================
# Request schema
# ==================================================

class PredictionRequest(BaseModel):

    features: dict[str, FiniteFloat]


# ==================================================
# Application lifecycle
# ==================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    mlflow.set_tracking_uri(TRACKING_URI)

    client = mlflow.MlflowClient()

    version = client.get_model_version_by_alias(
        MODEL_NAME,
        MODEL_ALIAS,
    )

    model_uri = (
        f"models:/{MODEL_NAME}/{version.version}"
    )

    print(f"Loading model: {model_uri}")

    model = mlflow.pyfunc.load_model(model_uri)

    schema = model.metadata.get_input_schema()

    if schema is None:
        raise RuntimeError("Missing model signature")

    features = schema.input_names()

    if not features:
        raise RuntimeError("Missing input features")

    app.state.model = model
    app.state.features = features
    app.state.model_version = version.version

    print("Model loaded successfully")
    print("Number of features:", len(features))

    try:
        yield

    finally:
        del app.state.model


# ==================================================
# FastAPI application
# ==================================================

app = FastAPI(
    title="KubeScale AI Prediction API",
    description="Experimental CPU forecasting service",
    version="0.1.0",
    lifespan=lifespan,
)


# ==================================================
# Prometheus monitoring middleware
# ==================================================

@app.middleware("http")
async def monitor_requests(request: Request, call_next):

    if (
        request.url.path != "/predict"
        or request.method != "POST"
    ):
        return await call_next(request)

    start = perf_counter()

    status = "500"

    try:

        response = await call_next(request)

        status = str(response.status_code)

        return response

    finally:

        PREDICTION_REQUESTS.labels(
            status=status
        ).inc()

        REQUEST_DURATION.observe(
            perf_counter() - start
        )


# ==================================================
# Health endpoint
# ==================================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
    }


# ==================================================
# Model information endpoint
# ==================================================

@app.get("/model")
def model_info(request: Request):

    return {
        "model_name": MODEL_NAME,
        "model_version": request.app.state.model_version,
        "loaded_from_alias": MODEL_ALIAS,
        "number_of_features": len(
            request.app.state.features
        ),
        "features": request.app.state.features,
        "horizon_minutes": 5,
        "unit": "normalized_cpu",
        "deployment_scope": "experimental",
    }


# ==================================================
# Prediction endpoint
# ==================================================

@app.post("/predict")
def predict(
    payload: PredictionRequest,
    request: Request,
):

    expected = request.app.state.features

    received = set(payload.features)

    missing = sorted(set(expected) - received)
    extra = sorted(received - set(expected))

    # Validate input features.

    if missing or extra:

        raise HTTPException(
            status_code=422,
            detail={
                "missing_features": missing,
                "unexpected_features": extra,
            },
        )

    # Convert JSON input into a DataFrame.

    X = pd.DataFrame(
        [payload.features],
        columns=expected,
        dtype="float64",
    )

    # Execute model inference and measure its duration.

    start = perf_counter()

    with INFERENCE_DURATION.time():

        result = request.app.state.model.predict(X)

    latency = (perf_counter() - start) * 1000

    prediction = float(
        np.asarray(result).reshape(-1)[0]
    )

    # Validate model output.

    if not np.isfinite(prediction):

        raise HTTPException(
            status_code=500,
            detail="Invalid model prediction",
        )

    return {
        "predicted_cpu": prediction,
        "horizon_minutes": 5,
        "unit": "normalized_cpu",
        "model_name": MODEL_NAME,
        "model_version": request.app.state.model_version,
        "inference_time_ms": round(latency, 4),
        "deployment_scope": "experimental",
    }


# ==================================================
# Prometheus metrics endpoint
# ==================================================

@app.get("/metrics", include_in_schema=False)
def metrics():

    return Response(
        content=generate_latest(),
        headers={
            "Content-Type": CONTENT_TYPE_LATEST,
        },
    )
