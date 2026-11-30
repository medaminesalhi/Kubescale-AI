from pathlib import Path
from time import perf_counter
import argparse
import json

import joblib
import mlflow
import numpy as np
import optuna
import pandas as pd
import yaml

from mlflow.models import infer_signature

from src.training.model_factory import create_model
from src.training.evaluate import evaluate_forecast
from src.training.train import log_model, sha256_file


# ==========================================
# Hyperparameter search spaces
# ==========================================

def suggest_parameters(trial, name):

    if name == "random_forest":

        return {
            "n_estimators": trial.suggest_int(
                "n_estimators", 50, 250, step=50
            ),

            "max_depth": trial.suggest_int(
                "max_depth", 5, 18
            ),

            "min_samples_leaf": trial.suggest_int(
                "min_samples_leaf", 2, 20
            ),

            "max_features": trial.suggest_float(
                "max_features", 0.4, 1.0
            ),
        }

    if name == "xgboost":

        return {
            "n_estimators": trial.suggest_int(
                "n_estimators", 100, 500, step=50
            ),

            "max_depth": trial.suggest_int(
                "max_depth", 3, 10
            ),

            "learning_rate": trial.suggest_float(
                "learning_rate",
                0.01,
                0.2,
                log=True,
            ),

            "subsample": trial.suggest_float(
                "subsample", 0.6, 1.0
            ),

            "colsample_bytree": trial.suggest_float(
                "colsample_bytree", 0.6, 1.0
            ),
        }

    if name == "catboost":

        return {
            "iterations": trial.suggest_int(
                "iterations", 100, 500, step=50
            ),

            "depth": trial.suggest_int(
                "depth", 4, 10
            ),

            "learning_rate": trial.suggest_float(
                "learning_rate",
                0.01,
                0.2,
                log=True,
            ),
        }

    raise ValueError(f"Unsupported model: {name}")


# ==========================================
# Optimization workflow
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--model",
        required=True,
        choices=[
            "random_forest",
            "xgboost",
            "catboost",
        ],
    )

    args = parser.parse_args()

    name = args.model

    # 1. Load configuration.

    with open("params.yaml") as file:
        params = yaml.safe_load(file)

    common = params["candidate_training"]["common"]

    tuning = params["tuning"]["common"]

    n_trials = params["tuning"]["models"][name][
        "n_trials"
    ]

    penalty = tuning["underprediction_weight"]

    initial_params = params["candidate_training"][
        "models"
    ][name]

    # 2. Load the feature schema.

    with open(common["schema_file"]) as file:
        schema = json.load(file)

    features = schema["features"]
    target = schema["target"]

    # 3. Load training and validation data.

    input_dir = Path(common["input_dir"])

    train_path = input_dir / "train.parquet"
    val_path = input_dir / "validation.parquet"

    train = pd.read_parquet(train_path)
    validation = pd.read_parquet(val_path)

    X_train = train[features].astype("float64")
    y_train = train[target].astype("float64")

    X_val = validation[features].astype("float64")
    y_val = validation[target].astype("float64")

    # Calculate the high-CPU threshold
    # exclusively from training data.

    peak_threshold = float(
        y_train.quantile(common["peak_quantile"])
    )

    if not (y_val >= peak_threshold).any():
        raise ValueError(
            "No high-CPU validation observations"
        )

    # 4. Define our optimization score.

    def calculate_score(metrics):

        return float(
            metrics["mae"]
            + penalty
            * metrics["peak_mean_underprediction"]
        )

    # 5. Evaluate Persistence.

    persistence = evaluate_forecast(
        y_val,
        validation["cpu_mean"],
        peak_threshold,
    )

    persistence_score = calculate_score(
        persistence
    )

    # 6. Configure MLflow.

    mlflow.set_tracking_uri(
        common["mlflow_tracking_uri"]
    )

    mlflow.set_experiment(
        common["experiment_name"]
    )

    # 7. Keep the best trained model in memory.

    best = {
        "score": float("inf"),
        "model": None,
        "metrics": None,
        "training_time": None,
        "trial": None,
        "run_id": None,
    }

    # 8. Define the Optuna objective.

    def objective(trial):

        hyperparameters = suggest_parameters(
            trial, name
        )

        with mlflow.start_run(
            run_name=f"{name}-trial-{trial.number}",
            nested=True,
        ) as child:

            mlflow.log_params(hyperparameters)

            mlflow.log_param("algorithm", name)
            mlflow.log_param(
                "trial_number", trial.number
            )

            model = create_model(
                name,
                hyperparameters,
                common,
            )

            start = perf_counter()

            model.fit(X_train, y_train)

            training_time = perf_counter() - start

            predictions = model.predict(X_val)

            metrics = evaluate_forecast(
                y_val,
                predictions,
                peak_threshold,
            )

            score = calculate_score(metrics)

            if not np.isfinite(score):
                raise ValueError("Invalid trial score")

            mlflow.log_metrics({
                f"val_{key}": value
                for key, value in metrics.items()
            })

            mlflow.log_metric(
                "objective_score", score
            )

            mlflow.log_metric(
                "training_time_seconds",
                training_time,
            )

            trial.set_user_attr(
                "mlflow_run_id",
                child.info.run_id,
            )

            if score < best["score"]:

                best.update({
                    "score": score,
                    "model": model,
                    "metrics": metrics,
                    "training_time": training_time,
                    "trial": trial.number,
                    "run_id": child.info.run_id,
                })

            print(
                f"Trial {trial.number} | "
                f"MAE={metrics['mae']:.6f} | "
                f"Score={score:.6f}",
                flush=True,
            )

            return score

    # 9. Create the parent MLflow run.

    with mlflow.start_run(
        run_name=f"{name}-optuna"
    ) as parent:

        mlflow.log_params({
            "algorithm": name,
            "n_trials": n_trials,
            "underprediction_weight": penalty,
            "peak_threshold": peak_threshold,
            "sampler": "TPE",
            "random_state": tuning["random_state"],
            "number_of_features": len(features),
            "horizon_minutes": schema["horizon_minutes"],
        })

        mlflow.set_tags({
            "project": "kubescale-ai",
            "phase": "hyperparameter_optimization",
            "dataset": "alibaba_microservices_2022",
            "dataset_type": "external",
            "train_sha256": sha256_file(train_path),
            "validation_sha256": sha256_file(val_path),
        })

        # 10. Create the Optuna study.

        sampler = optuna.samplers.TPESampler(
            seed=tuning["random_state"],
            n_startup_trials=tuning[
                "n_startup_trials"
            ],
        )

        study = optuna.create_study(
            direction="minimize",
            sampler=sampler,
        )

        # Evaluate our existing configuration first.

        study.enqueue_trial(initial_params)

        # 11. Execute optimization.

        study.optimize(
            objective,
            n_trials=n_trials,
            n_jobs=1,
            gc_after_trial=True,
        )

        # 12. Retrieve the best model.

        best_model = best["model"]

        if best_model is None:
            raise RuntimeError("No successful trial")

        # 13. Save the trained model.

        model_dir = Path(common["model_dir"])

        model_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        model_file = (
            model_dir / f"tuned_{name}.joblib"
        )

        joblib.dump(best_model, model_file)

        # 14. Log the selected model to MLflow.

        predictions = best_model.predict(X_val)

        signature = infer_signature(
            X_val.head(5),
            predictions[:5],
        )

        model_info = log_model(
            name,
            best_model,
            signature,
        )

        mlflow.log_params({
            f"best_{key}": value
            for key, value in study.best_params.items()
        })

        mlflow.log_metrics({
            f"val_{key}": value
            for key, value in best["metrics"].items()
        })

        mlflow.log_metrics({
            "objective_score": best["score"],
            "persistence_score": persistence_score,
            "training_time_seconds": best["training_time"],
        })

        # 15. Calculate improvements.

        mae_improvement = (
            100 * (
                1
                - best["metrics"]["mae"]
                / persistence["mae"]
            )
            if persistence["mae"] > 0
            else None
        )

        score_improvement = (
            100 * (
                1 - best["score"] / persistence_score
            )
            if persistence_score > 0
            else None
        )

        # 16. Generate the optimization report.

        report = {
            "model": f"tuned_{name}",
            "n_trials": len(study.trials),
            "best_trial": best["trial"],
            "best_params": study.best_params,
            "objective_score": best["score"],
            "persistence_score": persistence_score,
            "score_improvement_percent": score_improvement,
            "mae_improvement_percent": mae_improvement,
            "training_time_seconds": best["training_time"],
            "validation": best["metrics"],
            "persistence": persistence,
            "peak_threshold": peak_threshold,
            "underprediction_weight": penalty,
            "mlflow_run_id": parent.info.run_id,
            "best_trial_run_id": best["run_id"],
            "mlflow_model_uri": model_info.model_uri,
        }

        report_dir = Path(common["report_dir"])

        report_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_file = (
            report_dir / f"tuned_{name}.json"
        )

        with open(report_file, "w") as file:
            json.dump(report, file, indent=4)

        # Save the optimization history.

        trials_file = (
            report_dir / f"tuned_{name}_trials.csv"
        )

        study.trials_dataframe().to_csv(
            trials_file,
            index=False,
        )

        mlflow.log_artifact(str(report_file))
        mlflow.log_artifact(str(trials_file))

        mlflow.log_dict(
            schema,
            "feature_schema.json",
        )

        print(json.dumps(report, indent=4))

    print("\nOptimization completed:", name)


if __name__ == "__main__":
    main()