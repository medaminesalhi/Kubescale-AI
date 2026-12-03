
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from fastapi.testclient import TestClient

from apps.prediction import main


FEATURES = [
    "cpu_millicores",
    "memory_mib",
    "requests_per_second",
    "replicas",
    "cpu_throttling_percent",
    "cpu_millicores_lag_1",
    "cpu_millicores_lag_5",
    "cpu_millicores_lag_10",
    "cpu_millicores_rolling_mean_3",
    "cpu_millicores_rolling_mean_5",
    "requests_per_second_lag_1",
    "requests_per_second_lag_5",
    "requests_per_second_lag_10",
    "requests_per_second_rolling_mean_3",
    "requests_per_second_rolling_mean_5",
]


PAYLOAD = {
    "features": {
        feature: 10.0
        for feature in FEATURES
    }
}


@pytest.fixture
def kubernetes_client(monkeypatch):

    monkeypatch.setattr(
        main,
        "MODEL_NAME",
        "kubescale-kubernetes-cpu-forecaster",
    )

    monkeypatch.setattr(
        main,
        "MODEL_ALIAS",
        "shadow",
    )

    monkeypatch.setattr(
        main,
        "PREDICTION_UNIT",
        "millicores",
    )

    registry = Mock()

    registry.get_model_version_by_alias.return_value = (
        SimpleNamespace(version="1")
    )

    schema = Mock()

    schema.input_names.return_value = FEATURES

    model = Mock()

    model.metadata.get_input_schema.return_value = schema

    model.predict.return_value = np.array([450.0])

    monkeypatch.setattr(
        main.mlflow,
        "set_tracking_uri",
        Mock(),
    )

    monkeypatch.setattr(
        main.mlflow,
        "MlflowClient",
        Mock(return_value=registry),
    )

    monkeypatch.setattr(
        main.mlflow.pyfunc,
        "load_model",
        Mock(return_value=model),
    )

    with TestClient(main.app) as client:
        yield client


def test_kubernetes_model_information(
    kubernetes_client,
):

    response = kubernetes_client.get("/model")

    assert response.status_code == 200

    data = response.json()

    assert data["unit"] == "millicores"

    assert data["number_of_features"] == 15

    assert data["loaded_from_alias"] == "shadow"

    assert data["horizon_minutes"] == 5


def test_millicores_prediction(
    kubernetes_client,
):

    response = kubernetes_client.post(
        "/predict",
        json=PAYLOAD,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["predicted_cpu"] == 450.0

    assert data["unit"] == "millicores"


def test_negative_prediction_rejected(
    kubernetes_client,
):

    main.app.state.model.predict.return_value = (
        np.array([-20.0])
    )

    response = kubernetes_client.post(
        "/predict",
        json=PAYLOAD,
    )

    assert response.status_code == 500


def test_invalid_prediction_shape(
    kubernetes_client,
):

    main.app.state.model.predict.return_value = (
        np.array([100.0, 200.0])
    )

    response = kubernetes_client.post(
        "/predict",
        json=PAYLOAD,
    )

    assert response.status_code == 500
