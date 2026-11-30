
from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import shap


def main():

    output = Path("reports/alibaba/explainability")
    output.mkdir(parents=True, exist_ok=True)

    # Load feature schema.

    with open(
        "data/features/alibaba/feature_schema.json"
    ) as file:
        schema = json.load(file)

    features = schema["features"]
    target = schema["target"]

    # Load validation data only.

    df = pd.read_parquet(
        "data/features/alibaba_split/validation.parquet"
    )

    X = df[features].astype("float64")

    y = df[target].to_numpy()

    # Load our leading candidate.

    model = joblib.load(
        "models/alibaba/tuned_random_forest.joblib"
    )

    predictions = model.predict(X)

    # Analyze prediction errors.

    results = df[
        ["msname", "timestamp", "cpu_mean"]
    ].copy()

    results["actual"] = y
    results["predicted"] = predictions

    results["absolute_error"] = np.abs(
        y - predictions
    )

    results["underprediction"] = np.maximum(
        y - predictions, 0
    )

    results["actual_cpu_change"] = (
        y - results["cpu_mean"]
    )

    results.to_parquet(
        output / "validation_predictions.parquet",
        index=False,
    )

    print("\nLargest underpredictions:")

    print(
        results.nlargest(10, "underprediction")
        .to_string(index=False)
    )

    # Explain a sample of validation predictions.

    sample = X.sample(
        n=min(200, len(X)),
        random_state=42,
    )

    explainer = shap.TreeExplainer(
        model,
        feature_perturbation="tree_path_dependent",
    )

    print("\nComputing SHAP values...", flush=True)

    shap_values = explainer(sample)

    # Calculate global feature importance.

    importance = pd.DataFrame({
        "feature": features,
        "mean_absolute_shap": np.abs(
            shap_values.values
        ).mean(axis=0),
    }).sort_values(
        "mean_absolute_shap",
        ascending=False,
    )

    importance.to_csv(
        output / "shap_importance.csv",
        index=False,
    )

    print("\nTop 15 features:")

    print(
        importance.head(15)
        .to_string(index=False)
    )

    # Global feature importance plot.

    shap.plots.bar(
        shap_values,
        max_display=15,
        show=False,
    )

    plt.savefig(
        output / "shap_importance.png",
        dpi=150,
        bbox_inches="tight",
    )

    plt.close("all")

    # Global contribution distribution.

    shap.plots.beeswarm(
        shap_values,
        max_display=15,
        show=False,
    )

    plt.savefig(
        output / "shap_beeswarm.png",
        dpi=150,
        bbox_inches="tight",
    )

    plt.close("all")

    # Explain the largest underprediction.

    worst_index = int(
        np.argmax(y - predictions)
    )

    worst_sample = X.iloc[[worst_index]]

    worst_shap = explainer(worst_sample)

    shap.plots.waterfall(
        worst_shap[0],
        max_display=15,
        show=False,
    )

    plt.savefig(
        output / "shap_worst_prediction.png",
        dpi=150,
        bbox_inches="tight",
    )

    plt.close("all")

    print("\nAnalysis completed.")
    print("Reports:", output)


if __name__ == "__main__":
    main()
