
from pathlib import Path
from time import perf_counter
from hashlib import file_digest
import argparse
import json

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import yaml

from mlflow.models import infer_signature

from src.training.model_factory import create_model
from src.training.evaluate import evaluate_forecast


def sha256_file(path):

    with open(path, "rb") as file:
        return file_digest(file, "sha256").hexdigest()


def log_model(name, model, signature):

    if name == "xgboost":
        import mlflow.xgboost as flavor
    elif name == "lightgbm":
        import mlflow.lightgbm as flavor
    elif name == "catboost":
        import mlflow.catboost as flavor
    else:
        return mlflow.sklearn.log_model(
            model,
            name="model",
            signature=signature,
            serialization_format="cloudpickle",
        )

    return flavor.log_model(
        model,
        name="model",
        signature=signature,
    )


def main():

    # 1. Read the requested algorithm.

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--model",
        required=True,
    )

    args = parser.parse_args()

    name = args.model

    # 2. Load configuration.

    with open("params.yaml") as file:
        config = yaml.safe_load(file)[
            "candidate_training"
        ]

    common = config["common"]

    hyperparameters = config["models"][name]

    with open(common["schema_file"]) as file:
        schema = json.load(file)

    features = schema["features"]
    target = schema["target"]

    # 3. Load datasets.

    input_dir = Path(common["input_dir"])

    train_path = input_dir / "train.parquet"
    val_path = input_dir / "validation.parquet"

    train = pd.read_parquet(train_path)
    validation = pd.read_parquet(val_path)

    if train.empty or validation.empty:
        raise ValueError("Empty dataset")

    X_train = train[features].astype("float64")
    y_train = train[target].astype("float64")

    X_val = validation[features].astype("float64")
    y_val = validation[target].astype("float64")

    print(f"Algorithm: {name}")
    print(f"Training dataset: {X_train.shape}")
    print(f"Validation dataset: {X_val.shape}")

    # 4. Calculate the peak threshold
    # exclusively from training data.

    peak_threshold = float(
        y_train.quantile(common["peak_quantile"])
    )

    # 5. Initialize the requested model.

    model = create_model(
        name,
        hyperparameters,
        common,
    )

    # 6. Configure MLflow.

    mlflow.set_tracking_uri(
        common["mlflow_tracking_uri"]
    )

    mlflow.set_experiment(
        common["experiment_name"]
    )

    with mlflow.start_run(run_name=name) as run:

        mlflow.log_params({
            "algorithm": name,
            **hyperparameters,
            "random_state": common["random_state"],
            "cpu_workers": common["n_jobs"],
            "number_of_features": len(features),
            "horizon_minutes": schema["horizon_minutes"],
            "train_rows": len(train),
            "validation_rows": len(validation),
            "peak_threshold": peak_threshold,
        })

        mlflow.set_tags({
            "project": "kubescale-ai",
            "dataset": "alibaba_microservices_2022",
            "dataset_type": "external",
            "task": "cpu_forecasting",
            "train_sha256": sha256_file(train_path),
            "validation_sha256": sha256_file(val_path),
        })

        # 7. Train the model.

        print("\nTraining...", flush=True)

        start = perf_counter()

        model.fit(X_train, y_train)

        training_time = perf_counter() - start

        # 8. Generate predictions.

        train_pred = model.predict(X_train)
        val_pred = model.predict(X_val)

        # 9. Evaluate the model.

        train_metrics = evaluate_forecast(
            y_train,
            train_pred,
            peak_threshold,
        )

        val_metrics = evaluate_forecast(
            y_val,
            val_pred,
            peak_threshold,
        )

        # Evaluate Persistence on the same data.

        persistence = evaluate_forecast(
            y_val,
            validation["cpu_mean"],
            peak_threshold,
        )

        improvement = None

        if persistence["mae"] > 0:

            improvement = 100 * (
                persistence["mae"]
                - val_metrics["mae"]
            ) / persistence["mae"]

        # 10. Log evaluation metrics.

        mlflow.log_metrics({
            f"train_{key}": value
            for key, value in train_metrics.items()
        })

        mlflow.log_metrics({
            f"val_{key}": value
            for key, value in val_metrics.items()
        })

        mlflow.log_metrics({
            f"baseline_{key}": value
            for key, value in persistence.items()
        })

        mlflow.log_metric(
            "training_time_seconds",
            training_time,
        )

        if improvement is not None:

            mlflow.log_metric(
                "mae_improvement_percent",
                improvement,
            )

        # 11. Save the local trained model.

        model_dir = Path(common["model_dir"])

        model_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        model_file = model_dir / f"{name}.joblib"

        joblib.dump(model, model_file)

        # 12. Log the model to MLflow.

        signature = infer_signature(
            X_val.head(5),
            val_pred[:5],
        )

        model_info = log_model(
            name,
            model,
            signature,
        )

        # 13. Generate evaluation report.

        report = {
            "model": name,
            "training_time_seconds": training_time,
            "number_of_features": len(features),
            "peak_threshold": peak_threshold,
            "train": train_metrics,
            "validation": val_metrics,
            "persistence": persistence,
            "mae_improvement_percent": improvement,
            "mlflow_run_id": run.info.run_id,
            "mlflow_model_uri": model_info.model_uri,
        }

        report_dir = Path(common["report_dir"])

        report_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_file = report_dir / f"{name}.json"

        with open(report_file, "w") as file:
            json.dump(report, file, indent=4)

        mlflow.log_artifact(str(report_file))

        mlflow.log_dict(
            schema,
            "feature_schema.json",
        )

        print(json.dumps(report, indent=4))

        print("\nMLflow run ID:", run.info.run_id)
        print("Model URI:", model_info.model_uri)

    print(f"\nTraining completed: {name}")


if __name__ == "__main__":
    main()
