from pathlib import Path
import json

import joblib
import pandas as pd

from src.training.evaluate import evaluate_forecast


def main():

    with open(
        "data/features/alibaba/feature_schema.json"
    ) as f:
        schema = json.load(f)

    with open(
        "reports/alibaba/tuned_random_forest.json"
    ) as f:
        config = json.load(f)

    test = pd.read_parquet(
        "data/features/alibaba_split/test.parquet"
    )

    X_test = test[schema["features"]].astype("float64")
    y_test = test[schema["target"]]

    threshold = config["peak_threshold"]
    penalty = config["underprediction_weight"]

    model = joblib.load(
        "models/alibaba/tuned_random_forest.joblib"
    )

    predictions = {
        "persistence": test["cpu_mean"],
        "tuned_random_forest": model.predict(X_test),
    }

    report = {}

    for name, predicted in predictions.items():

        metrics = evaluate_forecast(
            y_test,
            predicted,
            threshold,
        )

        if metrics["peak_rows"] == 0:
            raise ValueError("No high-CPU test observations")

        metrics["objective_score"] = (
            metrics["mae"]
            + penalty * metrics["peak_mean_underprediction"]
        )

        report[name] = metrics

    baseline_score = report["persistence"]["objective_score"]

    model_score = report["tuned_random_forest"]["objective_score"]

    report["score_improvement_percent"] = (
        100 * (1 - model_score / baseline_score)
        if baseline_score > 0 else None
    )

    report["test_rows"] = len(test)

    output = Path("reports/alibaba/final_test.json")

    with open(output, "w") as f:
        json.dump(report, f, indent=4)

    print(json.dumps(report, indent=4))


if __name__ == "__main__":
    main()