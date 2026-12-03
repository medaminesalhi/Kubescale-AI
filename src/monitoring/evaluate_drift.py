
import json
from pathlib import Path

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd

from evidently import Dataset, DataDefinition, Report
from evidently.core.datasets import Regression
from evidently.presets import (
    DataDriftPreset,
    RegressionPreset,
)


# ==========================================
# Configuration
# ==========================================

TRACKING_URI = "http://192.168.56.10:5000"

MODEL_NAME = "kubescale-alibaba-cpu-forecaster"

MODEL_VERSION = "1"

MODEL_URI = f"models:/{MODEL_NAME}/{MODEL_VERSION}"

SCHEMA_FILE = Path(
    "data/features/alibaba/feature_schema.json"
)

DATA_FILE = Path(
    "data/features/alibaba_split/validation.parquet"
)

OUTPUT_DIR = Path(
    "reports/alibaba/monitoring"
)


# ==========================================
# Prepare monitoring dataset
# ==========================================

def prepare_dataset(df, model, features, target):

    X = df[features].astype("float64")

    predictions = np.asarray(
        model.predict(X)
    ).reshape(-1)

    result = X.copy()

    result["actual"] = df[target].to_numpy()

    result["prediction"] = predictions

    if not np.isfinite(result.to_numpy()).all():

        raise ValueError(
            "Monitoring dataset contains invalid values"
        )

    return result


# ==========================================
# Save Evidently report
# ==========================================

def save_report(report, current, reference, name):

    snapshot = report.run(
        current,
        reference,
    )

    snapshot.save_html(
        str(OUTPUT_DIR / f"{name}.html")
    )

    (OUTPUT_DIR / f"{name}.json").write_text(
        snapshot.json(),
        encoding="utf-8",
    )

    print(f"Generated report: {name}")


# ==========================================
# Main monitoring pipeline
# ==========================================

def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    with open(SCHEMA_FILE) as f:

        schema = json.load(f)

    features = schema["features"]

    target = schema["target"]

    # Load historical observations.

    df = pd.read_parquet(DATA_FILE)

    df = df.sort_values("timestamp")

    timestamps = np.sort(
        df["timestamp"].unique()
    )

    midpoint = timestamps[len(timestamps) // 2]

    # Separate chronological windows.
    # Prevent reference targets crossing the boundary.

    reference_df = df[
        df["target_timestamp"] < midpoint
    ].copy()

    current_df = df[
        df["timestamp"] >= midpoint
    ].copy()

    if reference_df.empty or current_df.empty:

        raise ValueError(
            "Insufficient monitoring observations"
        )

    print("Reference rows:", len(reference_df))

    print("Current rows:", len(current_df))

    # Load the exact registered model version.

    mlflow.set_tracking_uri(TRACKING_URI)

    model = mlflow.pyfunc.load_model(MODEL_URI)

    # Generate predictions for both periods.

    reference = prepare_dataset(
        reference_df,
        model,
        features,
        target,
    )

    current = prepare_dataset(
        current_df,
        model,
        features,
        target,
    )

    # Define the regression task.

    definition = DataDefinition(

        numerical_columns=features + [
            "actual",
            "prediction",
        ],

        regression=[
            Regression(
                target="actual",
                prediction="prediction",
            )
        ],
    )

    reference_dataset = Dataset.from_pandas(
        reference,
        data_definition=definition,
    )

    current_dataset = Dataset.from_pandas(
        current,
        data_definition=definition,
    )

    # --------------------------------------
    # Data and prediction drift
    # --------------------------------------

    drift_report = Report([

        DataDriftPreset(
            columns=features + ["prediction"],
            drift_share=0.5,
        )

    ])

    save_report(
        drift_report,
        current_dataset,
        reference_dataset,
        "data_drift",
    )

    # --------------------------------------
    # Regression performance
    # --------------------------------------

    regression_report = Report([

        RegressionPreset()

    ])

    save_report(
        regression_report,
        current_dataset,
        reference_dataset,
        "regression",
    )

    # --------------------------------------
    # Print model error comparison
    # --------------------------------------

    for name, dataset in [

        ("reference", reference),
        ("current", current),

    ]:

        error = (
            dataset["actual"]
            - dataset["prediction"]
        )

        mae = float(
            np.abs(error).mean()
        )

        rmse = float(
            np.sqrt((error ** 2).mean())
        )

        print(f"\n{name.upper()}")

        print(f"MAE:  {mae:.8f}")

        print(f"RMSE: {rmse:.8f}")

    print("\nMonitoring completed successfully")


if __name__ == "__main__":

    main()
