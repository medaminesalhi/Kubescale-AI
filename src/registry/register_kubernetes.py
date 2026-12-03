
import hashlib
import json
import math
import os
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import mlflow.pyfunc
import numpy as np
import pandas as pd

from mlflow import MlflowClient
from mlflow.models import infer_signature


MODEL_NAME = "kubescale-kubernetes-cpu-forecaster"

MODEL_FILE = Path(
    "models/kubernetes/campaign_1h.joblib"
)

REPORT_FILE = Path(
    "reports/kubernetes/campaign_1h/evaluation.json"
)

FEATURE_DIR = Path("data/features/kubernetes_campaign")


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():

    report = json.loads(REPORT_FILE.read_text())

    rf = report["random_forest"]
    baseline = report["persistence"]

    model = joblib.load(MODEL_FILE)

    if sha256(MODEL_FILE) != report["model_sha256"]:
        raise RuntimeError("Model hash mismatch")

    features = report["features"]

    train = pd.read_parquet(
        FEATURE_DIR / "train.parquet"
    )

    test = pd.read_parquet(
        FEATURE_DIR / "test.parquet"
    )

    X_train = train[features].astype("float64")
    X_test = test[features].astype("float64")

    predictions = model.predict(X_test)

    gates = {
        "active_observations": rf["active_rows"] >= 10,

        "mae": (
            math.isfinite(rf["mae"])
            and rf["mae"] < baseline["mae"]
        ),

        "underprediction": (
            rf["mean_underprediction"]
            < baseline["mean_underprediction"]
        ),

        "valid_predictions": bool(
            np.isfinite(predictions).all()
            and (predictions >= 0).all()
        ),
    }

    print("Quality gates:")
    print(json.dumps(gates, indent=4))

    if not all(gates.values()):
        print("Model rejected. Shadow alias unchanged.")
        raise SystemExit(2)

    # Connect to MLflow.

    mlflow.set_tracking_uri(
        os.getenv(
            "MLFLOW_TRACKING_URI",
            "http://192.168.56.10:5000",
        )
    )

    mlflow.set_experiment(
        "kubescale-kubernetes-forecasting"
    )

    client = MlflowClient()

    fingerprint = sha256(REPORT_FILE)

    # Avoid duplicate registration of identical artifacts.

    versions = client.search_model_versions(
        f"name = '{MODEL_NAME}'",
        max_results=1000,
    )

    existing = next(
        (
            v for v in versions
            if v.tags.get("evaluation_sha256") == fingerprint
            and v.status == "READY"
        ),
        None,
    )

    if existing is None:

        with mlflow.start_run(
            run_name="ct-kubernetes-campaign"
        ):

            mlflow.log_params(model.get_params())

            mlflow.log_params({
                "training_rows": report["training_rows"],
                "test_rows": report["test_rows"],
                "horizon_minutes": 5,
                "number_of_features": len(features),
            })

            mlflow.log_metrics({
                "test_mae": rf["mae"],
                "test_rmse": rf["rmse"],
                "test_mean_underprediction": rf[
                    "mean_underprediction"
                ],
                "persistence_mae": baseline["mae"],
                "mae_improvement_percent": report[
                    "mae_improvement_percent"
                ],
            })

            mlflow.set_tags({
                "dataset_sha256": report["dataset_sha256"],
                "deployment_scope": "experimental",
                "evaluation_scope": "exploratory",
                "git_commit": os.getenv(
                    "GIT_COMMIT", "unknown"
                ),
            })

            signature = infer_signature(
                X_train,
                model.predict(X_train),
            )

            model_info = mlflow.sklearn.log_model(
                sk_model=model,
                name="model",
                signature=signature,
                serialization_format="cloudpickle",
            )

            mlflow.log_artifact(str(REPORT_FILE))

            existing = mlflow.register_model(
                model_uri=model_info.model_uri,
                name=MODEL_NAME,
                tags={
                    "evaluation_sha256": fingerprint,
                    "deployment_scope": "experimental",
                    "production_ready": "false",
                    "prediction_unit": "millicores",
                    "horizon_minutes": "5",
                },
            )

    # Verify the registered artifact before assigning its alias.

    uri = f"models:/{MODEL_NAME}/{existing.version}"

    registered_model = mlflow.pyfunc.load_model(uri)

    np.testing.assert_allclose(
        registered_model.predict(X_test),
        predictions,
        rtol=1e-7,
        atol=1e-8,
    )

    client.set_registered_model_alias(
        MODEL_NAME,
        "shadow",
        existing.version,
    )

    result = {
        "model_name": MODEL_NAME,
        "model_version": existing.version,
        "model_uri": uri,
        "alias": "shadow",
        "quality_gates": gates,
        "production_ready": False,
    }

    REPORT_FILE.with_name("registration.json").write_text(
        json.dumps(result, indent=4)
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
