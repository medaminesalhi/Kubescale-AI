
from pathlib import Path
from time import perf_counter
import json

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import yaml

from sklearn.linear_model import LinearRegression
from mlflow.models import infer_signature

from src.training.baseline import evaluate


def main():

    # 1. Load configuration

    with open("params.yaml") as file:
        config = yaml.safe_load(file)["linear_regression"]

    with open(config["schema_file"]) as file:
        schema = json.load(file)

    with open(config["baseline_report"]) as file:
        baseline = json.load(file)["validation"]

    features = schema["features"]
    target = schema["target"]

    input_dir = Path(config["input_dir"])

    # 2. Load training and validation datasets

    train = pd.read_parquet(
        input_dir / "train.parquet"
    )

    validation = pd.read_parquet(
        input_dir / "validation.parquet"
    )

    if train.empty or validation.empty:
        raise ValueError("Empty dataset")

    if baseline["rows"] != len(validation):
        raise ValueError("Baseline dataset mismatch")

    # 3. Separate input features and target

    X_train = train[features].astype("float64")
    y_train = train[target].astype("float64")

    X_val = validation[features].astype("float64")
    y_val = validation[target].astype("float64")

    print("X_train:", X_train.shape)
    print("y_train:", y_train.shape)

    print("X_val:", X_val.shape)
    print("y_val:", y_val.shape)

    # 4. Initialize model

    model = LinearRegression(
        fit_intercept=config["fit_intercept"]
    )

    # 5. Configure MLflow

    mlflow.set_tracking_uri(
        config["mlflow_tracking_uri"]
    )

    mlflow.set_experiment(
        config["experiment_name"]
    )

    with mlflow.start_run(
        run_name="linear-regression"
    ) as run:

        # 6. Log experiment parameters

        mlflow.log_params({
            "algorithm": "LinearRegression",
            "fit_intercept": config["fit_intercept"],
            "number_of_features": len(features),
            "horizon_minutes": schema["horizon_minutes"],
            "train_rows": len(train),
            "validation_rows": len(validation),
            "dataset": "alibaba_microservices_2022",
        })

        mlflow.set_tags({
            "project": "kubescale-ai",
            "task": "cpu_forecasting",
            "dataset_type": "external",
        })

        # 7. Train model

        print("\nTraining Linear Regression...")

        start = perf_counter()

        model.fit(X_train, y_train)

        training_time = perf_counter() - start

        # 8. Generate predictions

        train_predictions = model.predict(X_train)
        val_predictions = model.predict(X_val)

        # 9. Evaluate model

        train_metrics = evaluate(
            y_train.to_numpy(),
            train_predictions,
        )

        val_metrics = evaluate(
            y_val.to_numpy(),
            val_predictions,
        )

        val_metrics["out_of_range_fraction"] = float(
            np.mean(
                (val_predictions < 0)
                | (val_predictions > 1)
            )
        )

        # 10. Compare with Persistence

        mae_improvement = (
            100 * (
                baseline["mae"] - val_metrics["mae"]
            ) / baseline["mae"]
            if baseline["mae"] > 0
            else None
        )

        report = {
            "model": "linear_regression",
            "training_time_seconds": training_time,
            "number_of_features": len(features),
            "train": train_metrics,
            "validation": val_metrics,
            "persistence": baseline,
            "mae_improvement_percent": mae_improvement,
        }

        # 11. Log metrics to MLflow

        for name, value in train_metrics.items():
            mlflow.log_metric(
                f"train_{name}", value
            )

        for name, value in val_metrics.items():
            mlflow.log_metric(
                f"val_{name}", value
            )

        mlflow.log_metric(
            "training_time_seconds",
            training_time,
        )

        mlflow.log_metric(
            "baseline_mae",
            baseline["mae"],
        )

        if mae_improvement is not None:
            mlflow.log_metric(
                "mae_improvement_percent",
                mae_improvement,
            )

        # 12. Save local model

        model_file = Path(config["model_file"])

        model_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        joblib.dump(model, model_file)

        # 13. Save evaluation report

        report_file = Path(config["report_file"])

        report_file.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with open(report_file, "w") as file:
            json.dump(report, file, indent=4)

        # 14. Define MLflow model signature

        signature = infer_signature(
            X_val.head(5),
            val_predictions[:5],
        )

        # 15. Save model in MLflow

        model_info = mlflow.sklearn.log_model(
            sk_model=model,
            name="model",
            signature=signature,
            serialization_format="cloudpickle",
        )

        mlflow.log_artifact(str(report_file))

        mlflow.log_dict(
            schema,
            "feature_schema.json",
        )

        print(json.dumps(report, indent=4))

        print("\nMLflow run ID:", run.info.run_id)
        print("Model URI:", model_info.model_uri)

    print("\nTraining completed successfully.")


if __name__ == "__main__":
    main()
