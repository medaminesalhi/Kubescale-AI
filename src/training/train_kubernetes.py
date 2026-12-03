
import argparse
import hashlib
import json
import os
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd

from mlflow.models import infer_signature
from sklearn.ensemble import RandomForestRegressor


FEATURE_DIR = Path("data/features/kubernetes")
MODEL_DIR = Path("models/kubernetes")
REPORT_DIR = Path("reports/kubernetes")

HORIZON = 5

RAW_FEATURES = [
    "cpu_millicores",
    "memory_mib",
    "requests_per_second",
    "replicas",
    "cpu_throttling_percent",
]

TARGET = "target_cpu_millicores"


# ==========================================
# Feature engineering
# ==========================================

def build_features(df):

    df = df.copy()

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    df = df.sort_values("timestamp")

    if df["timestamp"].duplicated().any():
        raise ValueError("Duplicate timestamps")

    for column in RAW_FEATURES:
        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        )

    df = df.replace(
        [np.inf, -np.inf], np.nan
    )

    df = df.dropna(
        subset=["timestamp"] + RAW_FEATURES
    ).copy()

    df = df[
        (df[RAW_FEATURES] >= 0).all(axis=1)
        & (df["replicas"] > 0)
        & (df["cpu_throttling_percent"] <= 100)
    ].copy()

    # Prevent features from crossing missing periods.

    df["segment"] = (
        df["timestamp"].diff()
        != pd.Timedelta(minutes=1)
    ).cumsum()

    grouped = df.groupby("segment")

    features = RAW_FEATURES.copy()

    for column in [
        "cpu_millicores",
        "requests_per_second",
    ]:

        for lag in [1, 5, 10]:

            name = f"{column}_lag_{lag}"

            df[name] = grouped[column].shift(lag)

            features.append(name)

        for window in [3, 5]:

            name = f"{column}_rolling_mean_{window}"

            df[name] = grouped[column].transform(
                lambda s: s.rolling(window).mean()
            )

            features.append(name)

    # Future CPU consumption.

    df[TARGET] = grouped["cpu_millicores"].shift(
        -HORIZON
    )

    df["target_timestamp"] = grouped["timestamp"].shift(
        -HORIZON
    )

    df["target_throttling"] = grouped[
        "cpu_throttling_percent"
    ].shift(-HORIZON)

    df = df.dropna(
        subset=features + [
            TARGET,
            "target_timestamp",
            "target_throttling",
        ]
    )

    df = df[
        df["target_timestamp"] - df["timestamp"]
        == pd.Timedelta(minutes=HORIZON)
    ]

    return df.reset_index(drop=True), features


# ==========================================
# Chronological splitting
# ==========================================

def split_dataset(df):

    if len(df) < 100:
        raise ValueError(
            "Insufficient continuous telemetry"
        )

    boundary_1 = df.iloc[int(len(df) * 0.60)][
        "timestamp"
    ]

    boundary_2 = df.iloc[int(len(df) * 0.80)][
        "timestamp"
    ]

    train = df[
        df["target_timestamp"] < boundary_1
    ].copy()

    validation = df[
        (df["timestamp"] >= boundary_1)
        & (df["target_timestamp"] < boundary_2)
    ].copy()

    test = df[
        df["timestamp"] >= boundary_2
    ].copy()

    if min(len(train), len(validation), len(test)) < 20:
        raise ValueError("Insufficient split observations")

    return train, validation, test


# ==========================================
# Model evaluation
# ==========================================

def evaluate(actual, predicted):

    actual = np.asarray(actual)
    predicted = np.asarray(predicted)

    if not np.isfinite(predicted).all():
        raise ValueError("Invalid predictions")

    error = actual - predicted

    # Evaluate active periods separately.
    active = actual >= 100

    return {
        "mae": float(np.abs(error).mean()),

        "rmse": float(
            np.sqrt(np.mean(error ** 2))
        ),

        "mean_underprediction": float(
            np.maximum(error, 0).mean()
        ),

        "active_rows": int(active.sum()),

        "active_mae": (
            float(np.abs(error[active]).mean())
            if active.any() else None
        ),
    }


# ==========================================
# Training pipeline
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    for directory in [
        FEATURE_DIR, MODEL_DIR, REPORT_DIR
    ]:
        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    raw = pd.read_parquet(args.input)

    df, features = build_features(raw)

    train, validation, test = split_dataset(df)

    splits = {
        "train": train,
        "validation": validation,
        "test": test,
    }

    for name, data in splits.items():

        data.to_parquet(
            FEATURE_DIR / f"{name}.parquet",
            index=False,
        )

        print(f"{name}: {len(data)} rows")

    schema = {
        "features": features,
        "target": TARGET,
        "horizon_minutes": HORIZON,
        "unit": "millicores",
    }

    schema_path = FEATURE_DIR / "feature_schema.json"

    schema_path.write_text(
        json.dumps(schema, indent=4)
    )

    X_train = train[features].astype("float64")

    y_train = train[TARGET]

    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=8,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=2,
    )

    # Train only on training data.

    model.fit(X_train, y_train)

    with args.input.open("rb") as f:
        data_hash = hashlib.file_digest(
            f, "sha256"
        ).hexdigest()

    report = {
        "dataset": str(args.input),
        "dataset_sha256": data_hash,
        "raw_rows": len(raw),
        "usable_rows": len(df),
        "features": len(features),
        "horizon_minutes": HORIZON,
        "unit": "millicores",
        "splits": {},
    }

    # Compare with Persistence.

    for name, data in splits.items():

        X = data[features].astype("float64")

        actual = data[TARGET].to_numpy()

        predicted = model.predict(X)

        baseline = data["cpu_millicores"].to_numpy()

        ml_metrics = evaluate(actual, predicted)

        baseline_metrics = evaluate(actual, baseline)

        baseline_mae = baseline_metrics["mae"]

        improvement = (
            100 * (baseline_mae - ml_metrics["mae"])
            / baseline_mae
            if baseline_mae > 0 else None
        )

        report["splits"][name] = {
            "rows": len(data),
            "random_forest": ml_metrics,
            "persistence": baseline_metrics,
            "mae_improvement_percent": improvement,
            "throttled_target_rows": int(
                (data["target_throttling"] > 10).sum()
            ),
        }

    joblib.dump(
        model,
        MODEL_DIR / "random_forest.joblib",
    )

    # ======================================
    # MLflow tracking
    # ======================================

    mlflow.set_tracking_uri(
        os.getenv(
            "MLFLOW_TRACKING_URI",
            "http://192.168.56.10:5000",
        )
    )

    mlflow.set_experiment(
        "kubescale-kubernetes-forecasting"
    )

    with mlflow.start_run(
        run_name="kubernetes-random-forest"
    ) as run:

        mlflow.log_params({
            "algorithm": "random_forest",
            "n_estimators": 100,
            "max_depth": 8,
            "min_samples_leaf": 5,
            "random_state": 42,
            "horizon_minutes": HORIZON,
            "number_of_features": len(features),
        })

        mlflow.set_tags({
            "dataset": "kubernetes_prometheus",
            "dataset_sha256": data_hash,
            "deployment_scope": "experimental",
            "prediction_unit": "millicores",
        })

        for name, results in report["splits"].items():

            for algorithm in [
                "random_forest", "persistence"
            ]:

                for metric, value in results[
                    algorithm
                ].items():

                    if value is not None:
                        mlflow.log_metric(
                            f"{name}_{algorithm}_{metric}",
                            value,
                        )

            improvement = results[
                "mae_improvement_percent"
            ]

            if improvement is not None:
                mlflow.log_metric(
                    f"{name}_mae_improvement_percent",
                    improvement,
                )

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

        report["mlflow_run_id"] = run.info.run_id

        report["mlflow_model_uri"] = model_info.model_uri

        mlflow.log_artifact(str(schema_path))

        mlflow.log_dict(
            report,
            "evaluation.json",
        )

    output = REPORT_DIR / "evaluation.json"

    output.write_text(
        json.dumps(report, indent=4, allow_nan=False)
    )

    print(json.dumps(report, indent=4))

    print("\nTraining completed successfully")


if __name__ == "__main__":
    main()
