
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd

from sklearn.ensemble import RandomForestRegressor

from src.training.train_kubernetes import (
    build_features,
    evaluate,
    TARGET,
)


FEATURE_DIR = Path("data/features/kubernetes_campaign")

MODEL_FILE = Path(
    "models/kubernetes/campaign_1h.joblib"
)

REPORT_FILE = Path(
    "reports/kubernetes/campaign_1h/evaluation.json"
)


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)

    args = parser.parse_args()

    for directory in [
        FEATURE_DIR,
        MODEL_FILE.parent,
        REPORT_FILE.parent,
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    # Load our existing telemetry.

    raw = pd.read_parquet(args.input)

    raw["timestamp"] = pd.to_datetime(
        raw["timestamp"], utc=True
    )

    start = pd.to_datetime(args.start, utc=True)
    end = pd.to_datetime(args.end, utc=True)

    campaign = raw[
        raw["timestamp"].between(start, end)
    ].sort_values("timestamp")

    # Reuse feature engineering.

    df, features = build_features(campaign)

    # Preserve our previous chronological split.

    boundary = (
        campaign["timestamp"].min()
        + pd.Timedelta(minutes=40)
    )

    train = df[
        df["target_timestamp"] < boundary
    ].copy()

    test = df[
        df["timestamp"] >= boundary
    ].copy()

    if min(len(train), len(test)) == 0:
        raise ValueError("Insufficient campaign data")

    X_train = train[features].astype("float64")
    y_train = train[TARGET]

    X_test = test[features].astype("float64")
    y_test = test[TARGET].to_numpy()

    # Same model configuration as our experiment.

    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=8,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=2,
    )

    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    baseline = test["cpu_millicores"].to_numpy()

    rf_metrics = evaluate(y_test, predictions)

    baseline_metrics = evaluate(y_test, baseline)

    baseline_mae = baseline_metrics["mae"]

    improvement = (
        100 * (baseline_mae - rf_metrics["mae"])
        / baseline_mae
        if baseline_mae > 0 else None
    )

    # Save reproducible artifacts.

    joblib.dump(model, MODEL_FILE)

    train.to_parquet(
        FEATURE_DIR / "train.parquet",
        index=False,
    )

    test.to_parquet(
        FEATURE_DIR / "test.parquet",
        index=False,
    )

    pd.DataFrame({
        "timestamp": test["target_timestamp"],
        "actual_cpu": y_test,
        "random_forest": predictions,
        "persistence": baseline,
    }).to_csv(
        FEATURE_DIR / "predictions.csv",
        index=False,
    )

    report = {
        "dataset": str(args.input),
        "dataset_sha256": sha256(args.input),
        "model_sha256": sha256(MODEL_FILE),
        "campaign_start": str(start),
        "campaign_end": str(end),
        "raw_rows": len(campaign),
        "usable_rows": len(df),
        "training_rows": len(train),
        "test_rows": len(test),
        "features": features,
        "number_of_features": len(features),
        "horizon_minutes": 5,
        "unit": "millicores",
        "evaluation_scope": "exploratory",
        "random_forest": rf_metrics,
        "persistence": baseline_metrics,
        "mae_improvement_percent": improvement,
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=4, allow_nan=False)
    )

    print(json.dumps(report, indent=4))

    print("Campaign training completed")


if __name__ == "__main__":
    main()
