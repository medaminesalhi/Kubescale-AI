
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from fastapi.testclient import TestClient

from apps.prediction import main


# ----------------------------------------
# Fake model configuration
# ----------------------------------------

FEATURES = [
    "cpu_mean",
    "memory_mean",
    "cpu_mean_lag_1",
]

VALID_PAYLOAD = {
    "features": {
        "cpu_mean": 0.40,
        "memory_mean": 0.30,
        "cpu_mean_lag_1": 0.35,
    }
}


class FakeModel:

    def __init__(self):

        self.metadata = Mock()

        schema = Mock()
        schema.input_names.return_value = FEATURES

        self.metadata.get_input_schema.return_value = schema

        self.predict = Mock(
            return_value=np.array([0.42])
        )


# ----------------------------------------
# Reusable test environment
# ----------------------------------------

@pytest.fixture
def client(monkeypatch):

    fake_model = FakeModel()

    fake_registry = Mock()

    fake_registry.get_model_version_by_alias.return_value = (
        SimpleNamespace(version="1")
    )

    monkeypatch.setattr(
        main.mlflow,
        "set_tracking_uri",
        Mock(),
    )

    monkeypatch.setattr(
        main.mlflow,
        "MlflowClient",
        Mock(return_value=fake_registry),
    )

    monkeypatch.setattr(
        main.mlflow.pyfunc,
        "load_model",
        Mock(return_value=fake_model),
    )

    with TestClient(main.app) as test_client:
        yield test_client


# ----------------------------------------
# API tests
# ----------------------------------------

def test_health(client):

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_model_information(client):

    response = client.get("/model")

    assert response.status_code == 200

    data = response.json()

    assert data["model_version"] == "1"
    assert data["features"] == FEATURES
    assert data["number_of_features"] == 3
    assert data["horizon_minutes"] == 5
    assert data["unit"] == "normalized_cpu"
    assert data["deployment_scope"] == "experimental"


def test_valid_prediction(client):

    response = client.post(
        "/predict",
        json=VALID_PAYLOAD,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["predicted_cpu"] == pytest.approx(0.42)
    assert data["model_version"] == "1"
    assert data["inference_time_ms"] >= 0

    model = main.app.state.model

    model.predict.assert_called_once()

    X = model.predict.call_args.args[0]

    assert list(X.columns) == FEATURES
    assert X.shape == (1, 3)


def test_missing_feature(client):

    response = client.post(
        "/predict",
        json={
            "features": {
                "cpu_mean": 0.40,
                "memory_mean": 0.30,
            }
        },
    )

    assert response.status_code == 422

    assert "cpu_mean_lag_1" in (
        response.json()["detail"]["missing_features"]
    )

    main.app.state.model.predict.assert_not_called()


def test_unexpected_feature(client):

    payload = {
        "features": {
            **VALID_PAYLOAD["features"],
            "unknown_feature": 0.50,
        }
    }

    response = client.post(
        "/predict",
        json=payload,
    )

    assert response.status_code == 422

    assert "unknown_feature" in (
        response.json()["detail"]["unexpected_features"]
    )


def test_invalid_data_type(client):

    response = client.post(
        "/predict",
        json={
            "features": {
                "cpu_mean": "invalid",
                "memory_mean": 0.30,
                "cpu_mean_lag_1": 0.35,
            }
        },
    )

    assert response.status_code == 422


def test_missing_request_body(client):

    response = client.post("/predict")

    assert response.status_code == 422


def test_invalid_model_prediction(client):

    main.app.state.model.predict.return_value = (
        np.array([np.nan])
    )

    response = client.post(
        "/predict",
        json=VALID_PAYLOAD,
    )

    assert response.status_code == 500


def test_model_loading(client):

    main.mlflow.pyfunc.load_model.assert_called_once_with(
        f"models:/{main.MODEL_NAME}/1"
    )


def test_mlflow_unavailable(monkeypatch):

    monkeypatch.setattr(
        main.mlflow,
        "set_tracking_uri",
        Mock(),
    )

    fake_registry = Mock()

    fake_registry.get_model_version_by_alias.side_effect = (
        ConnectionError("MLflow unavailable")
    )

    monkeypatch.setattr(
        main.mlflow,
        "MlflowClient",
        Mock(return_value=fake_registry),
    )

    with pytest.raises(
        ConnectionError,
        match="MLflow unavailable",
    ):
        with TestClient(main.app):
            pass
