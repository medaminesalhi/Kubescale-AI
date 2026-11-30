
import numpy as np

from src.training.baseline import evaluate


def evaluate_forecast(actual, predicted, peak_threshold):

    actual = np.asarray(actual, dtype="float64")
    predicted = np.asarray(predicted, dtype="float64")

    if not np.isfinite(predicted).all():
        raise ValueError("Invalid model predictions")

    metrics = evaluate(actual, predicted)

    metrics["underprediction_rate"] = float(
        np.mean(predicted < actual)
    )

    metrics["mean_underprediction"] = float(
        np.mean(np.maximum(actual - predicted, 0))
    )

    metrics["out_of_range_fraction"] = float(
        np.mean((predicted < 0) | (predicted > 1))
    )

    # Evaluate high-CPU observations.

    peak_mask = actual >= peak_threshold

    metrics["peak_rows"] = int(peak_mask.sum())

    if peak_mask.any():

        peak_actual = actual[peak_mask]
        peak_predicted = predicted[peak_mask]

        metrics["peak_mae"] = float(
            np.mean(
                np.abs(peak_actual - peak_predicted)
            )
        )

        metrics["peak_underprediction_rate"] = float(
            np.mean(peak_predicted < peak_actual)
        )

        metrics["peak_mean_underprediction"] = float(
            np.mean(
                np.maximum(
                    peak_actual - peak_predicted, 0
                )
            )
        )

    return metrics
