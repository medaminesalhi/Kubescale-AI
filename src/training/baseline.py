
from pathlib import Path
import json

import numpy as np
import pandas as pd
import yaml


def evaluate(actual, predicted):

    errors = actual - predicted

    return {
        "mae": float(
            np.mean(np.abs(errors))
        ),
        "rmse": float(
            np.sqrt(np.mean(errors ** 2))
        ),
        "mean_prediction_error": float(
            np.mean(predicted - actual)
        ),
        "p95_absolute_error": float(
            np.quantile(np.abs(errors), 0.95)
        ),
    }


def main():

    with open("params.yaml") as file:
        config = yaml.safe_load(file)["baseline"]

    with open(config["schema_file"]) as file:
        schema = json.load(file)

    target = schema["target"]
    input_dir = Path(config["input_dir"])

    report = {
        "model": "persistence",
        "horizon_minutes": schema["horizon_minutes"],
    }

    # Use validation for initial model comparison.
    # Keep test untouched until final model selection.

    df = pd.read_parquet(
        input_dir / "validation.parquet"
    )

    actual = df[target].to_numpy(dtype="float64")

    predicted = df["cpu_mean"].to_numpy(
        dtype="float64"
    )

    report["validation"] = evaluate(
        actual, predicted
    )

    report["validation"]["rows"] = len(df)

    report_file = Path(config["report_file"])

    report_file.parent.mkdir(
        parents=True, exist_ok=True
    )

    with open(report_file, "w") as file:
        json.dump(report, file, indent=4)

    print(json.dumps(report, indent=4))

    print("\nPersistence baseline completed.")


if __name__ == "__main__":
    main()
