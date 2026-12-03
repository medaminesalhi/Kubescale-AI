
import os
import json
import hashlib
from pathlib import Path

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd

from mlflow import MlflowClient

from src.training.evaluate import evaluate_forecast


# Configuration

TRACKING_URI = os.getenv(
    "MLFLOW_TRACKING_URI",
    "http://192.168.56.10:5000",
)

MODEL_NAME = "kubescale-alibaba-cpu-forecaster"

REPORT_DIR = Path("reports/alibaba")

MIN_IMPROVEMENT_PERCENT = 1.0

MAX_PEAK_DEGRADATION = 0.10

UNDERPREDICTION_WEIGHT = 0.2


def evaluate_model(model, X, y, peak_threshold):

    predictions = np.asarray(
        model.predict(X)
    ).reshape(-1)

    if len(predictions) != len(y):
        raise ValueError("Invalid prediction length")

    if not np.isfinite(predictions).all():
        raise ValueError("Non-finite predictions")

    metrics = evaluate_forecast(
        y,
        predictions,
        peak_threshold,
    )

    metrics["objective_score"] = (
        metrics["mae"]
        + UNDERPREDICTION_WEIGHT
        * metrics["peak_mean_underprediction"]
    )

    return metrics


def main():

    mlflow.set_tracking_uri(TRACKING_URI)

    client = MlflowClient()

    # Load candidate training results

    report = json.loads(
        (REPORT_DIR / "tuned_random_forest.json").read_text()
    )

    candidate_uri = report["mlflow_model_uri"]
    candidate_run_id = report["mlflow_run_id"]

    peak_threshold = report["peak_threshold"]

    # Resolve the current champion

    champion = client.get_model_version_by_alias(
        MODEL_NAME,
        "champion",
    )

    champion_uri = (
        f"models:/{MODEL_NAME}/{champion.version}"
    )

    print("Champion:", champion_uri)
    print("Candidate:", candidate_uri)

    # Load evaluation data

    schema = json.loads(
        Path(
            "data/features/alibaba/feature_schema.json"
        ).read_text()
    )

    validation_path = Path(
        "data/features/alibaba_split/validation.parquet"
    )

    df = pd.read_parquet(validation_path)

    X = df[schema["features"]].astype("float64")

    y = df[schema["target"]].to_numpy()

    with validation_path.open("rb") as f:
        validation_hash = hashlib.file_digest(
            f, "sha256"
        ).hexdigest()

    # Load both models

    champion_model = mlflow.pyfunc.load_model(
        champion_uri
    )

    candidate_model = mlflow.pyfunc.load_model(
        candidate_uri
    )

    # Verify API compatibility

    for model in [champion_model, candidate_model]:

        signature = model.metadata.get_input_schema()

        if (
            signature is None
            or signature.input_names() != schema["features"]
        ):
            raise ValueError("Incompatible model schema")

    # Evaluate both models on the same observations

    champion_metrics = evaluate_model(
        champion_model, X, y, peak_threshold
    )

    candidate_metrics = evaluate_model(
        candidate_model, X, y, peak_threshold
    )

    persistence_metrics = evaluate_forecast(
        y,
        df["cpu_mean"].to_numpy(),
        peak_threshold,
    )

    persistence_score = (
        persistence_metrics["mae"]
        + UNDERPREDICTION_WEIGHT
        * persistence_metrics["peak_mean_underprediction"]
    )

    champion_score = champion_metrics["objective_score"]

    candidate_score = candidate_metrics["objective_score"]

    if champion_score <= 0:
        raise ValueError("Invalid champion score")

    improvement = (
        (champion_score - candidate_score)
        / champion_score
        * 100
    )

    # Quality gates

    gates = {
        "beats_persistence": bool(
            candidate_score < persistence_score
        ),

        "beats_champion": bool(
            improvement >= MIN_IMPROVEMENT_PERCENT
        ),

        "peak_safety": bool(
            candidate_metrics["peak_mean_underprediction"]
            <= champion_metrics["peak_mean_underprediction"]
            * (1 + MAX_PEAK_DEGRADATION)
        ),

        "valid_predictions": bool(
            candidate_metrics["out_of_range_fraction"] == 0
        ),
    }

    eligible = all(gates.values())

    # Avoid duplicate registration of the same run

    versions = client.search_model_versions(
        f"name = '{MODEL_NAME}'",
        max_results=1000,
    )

    existing = next(
        (
            version for version in versions
            if version.run_id == candidate_run_id
            or version.tags.get("candidate_uri") == candidate_uri
        ),
        None,
    )

    challenger_version = None

    # Register candidates that pass the baseline
    # and prediction validity gates.

    if gates["beats_persistence"] and gates["valid_predictions"]:

        if existing is None:

            existing = mlflow.register_model(
                model_uri=candidate_uri,
                name=MODEL_NAME,
                tags={
                    "candidate_uri": candidate_uri,
                    "deployment_scope": "experimental",
                    "production_ready": "false",
                },
            )

        challenger_version = existing.version

        if str(challenger_version) != str(champion.version):

            client.set_registered_model_alias(
                MODEL_NAME,
                "challenger",
                challenger_version,
            )

            client.set_model_version_tag(
                MODEL_NAME,
                challenger_version,
                "promotion_eligible",
                str(eligible).lower(),
            )

            client.set_model_version_tag(
                MODEL_NAME,
                challenger_version,
                "champion_score_improvement_percent",
                str(improvement),
            )

            client.set_model_version_tag(
                MODEL_NAME,
                challenger_version,
                "compared_against_version",
                str(champion.version),
            )

            client.set_model_version_tag(
                MODEL_NAME,
                challenger_version,
                "validation_sha256",
                validation_hash,
            )

    # Save comparison report

    result = {
        "model_name": MODEL_NAME,
        "champion_version": champion.version,
        "challenger_version": challenger_version,
        "candidate_run_id": candidate_run_id,
        "candidate_uri": candidate_uri,
        "validation_sha256": validation_hash,
        "validation_rows": len(df),
        "persistence_score": persistence_score,
        "champion": champion_metrics,
        "challenger": candidate_metrics,
        "improvement_percent": improvement,
        "quality_gates": gates,
        "promotion_eligible": eligible,
        "champion_updated": False,
    }

    output = REPORT_DIR / "champion_challenger.json"

    output.write_text(
        json.dumps(result, indent=4, allow_nan=False) + "\n"
    )

    print(json.dumps(result, indent=4))

    if eligible:
        print("Challenger eligible for promotion")
    else:
        print("Keep existing champion")

    print("Champion alias remains unchanged")


if __name__ == "__main__":
    main()
