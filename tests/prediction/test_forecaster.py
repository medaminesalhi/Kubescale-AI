
import io
import json

import pandas as pd
import pytest

from apps.prediction import forecaster as f

from src.training.train_kubernetes import (
    build_features as training_features,
)


@pytest.fixture
def history():

    return {
        "cpu_millicores": [
            float(i * 10) for i in range(11)
        ],
        "memory_mib": [150.0] * 11,
        "requests_per_second": [
            float(i) for i in range(11)
        ],
        "replicas": [4.0] * 11,
        "cpu_throttling_percent": [2.0] * 11,
    }


def test_feature_count(history):

    features = f.build_features(history)

    assert len(features) == 15


def test_lag_features(history):

    features = f.build_features(history)

    assert features["cpu_millicores"] == 100.0
    assert features["cpu_millicores_lag_1"] == 90.0
    assert features["cpu_millicores_lag_5"] == 50.0
    assert features["cpu_millicores_lag_10"] == 0.0


def test_rolling_features(history):

    features = f.build_features(history)

    assert features["cpu_millicores_rolling_mean_3"] == 90.0
    assert features["cpu_millicores_rolling_mean_5"] == 80.0

    assert features[
        "requests_per_second_rolling_mean_5"
    ] == 8.0


def test_training_serving_parity(history):

    raw = pd.DataFrame({
        name: values + [values[-1]] * 5
        for name, values in history.items()
    })

    raw["timestamp"] = pd.date_range(
        "2026-12-03",
        periods=16,
        freq="min",
        tz="UTC",
    )

    training_data, names = training_features(raw)

    live = f.build_features(history)

    assert len(training_data) == 1
    assert set(names) == set(live)

    for name in names:

        assert live[name] == pytest.approx(
            training_data.iloc[0][name]
        )


@pytest.mark.parametrize(
    "column,values",
    [
        ("cpu_millicores", [10.0] * 5),
        ("cpu_millicores", [float("nan")] * 11),
        ("memory_mib", [-1.0] * 11),
        ("replicas", [0.0] * 11),
        ("cpu_throttling_percent", [101.0] * 11),
    ],
)
def test_invalid_history(history, column, values):

    history[column] = values

    with pytest.raises(ValueError):

        f.build_features(history)


def test_http_json(monkeypatch):

    def fake_urlopen(request, timeout):

        assert timeout == 5

        assert request.full_url.endswith(
            "?step=60"
        )

        assert json.loads(request.data) == {
            "value": 100
        }

        return io.BytesIO(
            b'{"status": "success"}'
        )

    monkeypatch.setattr(
        f, "urlopen", fake_urlopen
    )

    result = f.request_json(
        "http://localhost",
        params={"step": 60},
        payload={"value": 100},
    )

    assert result["status"] == "success"


def test_query_history(monkeypatch):

    payload = {
        "status": "success",
        "data": {
            "result": [{
                "values": [
                    [ts, "100.0"]
                    for ts in range(600, 1201, 60)
                ]
            }]
        },
    }

    monkeypatch.setattr(
        f,
        "request_json",
        lambda *args, **kwargs: payload,
    )

    values = f.query_history("test_metric", 1200)

    assert values == [100.0] * 11


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "error"},
        {
            "status": "success",
            "data": {"result": []},
        },
        {
            "status": "success",
            "data": {
                "result": [{
                    "values": [[1200, "100"]]
                }]
            },
        },
        {
            "status": "success",
            "data": {
                "result": [{
                    "values": [
                        [ts, "NaN"]
                        for ts in range(600, 1201, 60)
                    ]
                }]
            },
        },
    ],
)
def test_invalid_prometheus_response(
    monkeypatch,
    payload,
):

    monkeypatch.setattr(
        f,
        "request_json",
        lambda *args, **kwargs: payload,
    )

    with pytest.raises(
        (ValueError, RuntimeError)
    ):
        f.query_history("test_metric", 1200)


def mock_prediction(
    monkeypatch,
    history,
    prediction=650.0,
    unit="millicores",
    response_unit="millicores",
):

    query_to_name = {
        query: name
        for name, query in f.QUERIES.items()
    }

    monkeypatch.setattr(
        f,
        "query_history",
        lambda expression, end: history[
            query_to_name[expression]
        ],
    )

    monkeypatch.setattr(
        f.time,
        "time",
        lambda: 1201.0,
    )

    def fake_request(url, **kwargs):

        if url.endswith("/model"):

            return {
                "model_name": f.MODEL_NAME,
                "model_version": "1",
                "unit": unit,
                "horizon_minutes": 5,
                "features": list(
                    f.build_features(history)
                ),
            }

        assert len(
            kwargs["payload"]["features"]
        ) == 15

        return {
            "predicted_cpu": prediction,
            "model_name": f.MODEL_NAME,
            "model_version": "1",
            "unit": response_unit,
            "horizon_minutes": 5,
        }

    monkeypatch.setattr(
        f, "request_json", fake_request
    )


def test_forecast_once(monkeypatch, history):

    mock_prediction(monkeypatch, history)

    cores, timestamp = f.forecast_once(1200)

    assert cores == pytest.approx(0.65)
    assert timestamp == 1200


def test_incompatible_model(monkeypatch, history):

    mock_prediction(
        monkeypatch,
        history,
        unit="normalized_cpu",
    )

    with pytest.raises(ValueError):

        f.forecast_once(1200)


def test_invalid_prediction_contract(
    monkeypatch, history
):

    mock_prediction(
        monkeypatch,
        history,
        response_unit="normalized_cpu",
    )

    with pytest.raises(ValueError):

        f.forecast_once(1200)


@pytest.mark.parametrize(
    "prediction",
    [-10, float("nan")],
)
def test_invalid_prediction(
    monkeypatch, history, prediction
):

    mock_prediction(
        monkeypatch,
        history,
        prediction=prediction,
    )

    with pytest.raises(ValueError):

        f.forecast_once(1200)


def test_stale_forecast(monkeypatch, history):

    mock_prediction(monkeypatch, history)

    with pytest.raises(ValueError):

        f.forecast_once(1000)


def test_valid_exporter(monkeypatch):

    monkeypatch.setattr(
        f.time,
        "time",
        lambda: 1201.0,
    )

    collector = f.ForecastCollector()

    collector.snapshot = (0.65, 1200)

    metrics = {
        metric.name: metric.samples[0].value
        for metric in collector.collect()
    }

    assert metrics["kubescale_forecast_valid"] == 1

    assert metrics[
        "kubescale_predicted_cpu_cores"
    ] == pytest.approx(0.65)

    assert metrics[
        "kubescale_forecast_target_timestamp_seconds"
    ] == 1500


@pytest.mark.parametrize(
    "snapshot",
    [None, (0.65, 1000)],
)
def test_unavailable_exporter(
    monkeypatch, snapshot
):

    monkeypatch.setattr(
        f.time,
        "time",
        lambda: 1201.0,
    )

    collector = f.ForecastCollector()

    collector.snapshot = snapshot

    metrics = {
        metric.name: metric.samples[0].value
        for metric in collector.collect()
    }

    assert metrics["kubescale_forecast_valid"] == 0

    assert "kubescale_predicted_cpu_cores" not in metrics


def test_successful_cycle(monkeypatch):

    collector = f.ForecastCollector()

    monkeypatch.setattr(
        f,
        "forecast_once",
        lambda end: (0.65, end),
    )

    f.run_cycle(collector)

    assert collector.snapshot[0] == 0.65


def test_failed_cycle(monkeypatch):

    collector = f.ForecastCollector()

    collector.snapshot = (0.65, 1200)

    def fail(end):

        raise RuntimeError("Prometheus unavailable")

    monkeypatch.setattr(
        f, "forecast_once", fail
    )

    f.run_cycle(collector)

    assert collector.snapshot is None
