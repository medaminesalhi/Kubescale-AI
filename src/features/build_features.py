
from pathlib import Path
import json

import numpy as np
import pandas as pd
import yaml


def main():

    with open("params.yaml") as file:
        params = yaml.safe_load(file)

    config = params["features"]

    interval = params["validation"][
        "expected_interval_ms"
    ]

    if interval != 60000:
        raise ValueError("Expected one-minute observations")

    input_file = Path(config["input_file"])
    output_dir = Path(config["output_dir"])

    output_dir.mkdir(parents=True, exist_ok=True)

    horizon = config["horizon_minutes"]

    # 1. Load aggregated dataset

    df = pd.read_parquet(input_file)

    if df.empty:
        raise ValueError("Empty aggregated dataset")

    df = df.sort_values(
        ["msname", "timestamp"]
    ).reset_index(drop=True)

    initial_rows = len(df)

    if df.duplicated(["msname", "timestamp"]).any():
        raise ValueError("Duplicate service timestamps")

    print(f"Input observations: {initial_rows:,}")

    # 2. Detect interruptions in time series

    intervals = (
        df.groupby("msname")["timestamp"]
        .diff()
    )

    df["segment_id"] = (
        intervals.ne(interval)
        .groupby(df["msname"])
        .cumsum()
    )

    groups = ["msname", "segment_id"]

    grouped = df.groupby(groups, sort=False)

    # 3. Current observation features

    feature_columns = [
        "observed_instances",
        "node_count",
        "cpu_mean",
        "cpu_min",
        "cpu_max",
        "cpu_std",
        "memory_mean",
        "memory_min",
        "memory_max",
        "memory_std",
    ]

    # 4. Generate lag features

    for metric in ["cpu_mean", "memory_mean"]:

        for lag in config["lag_minutes"]:

            name = f"{metric}_lag_{lag}"

            df[name] = grouped[metric].shift(lag)

            feature_columns.append(name)

    # 5. Generate rolling statistics

    for metric in ["cpu_mean", "memory_mean"]:

        for window in config["rolling_windows"]:

            mean_name = f"{metric}_rolling_mean_{window}"
            std_name = f"{metric}_rolling_std_{window}"

            df[mean_name] = grouped[metric].transform(
                lambda x: x.rolling(
                    window=window,
                    min_periods=window,
                ).mean()
            )

            df[std_name] = grouped[metric].transform(
                lambda x: x.rolling(
                    window=window,
                    min_periods=window,
                ).std()
            )

            feature_columns.extend([
                mean_name,
                std_name,
            ])

    # 6. Generate CPU and memory changes

    for metric in ["cpu_mean", "memory_mean"]:

        for lag in [1, 5]:

            name = f"{metric}_change_{lag}"

            df[name] = (
                df[metric]
                - grouped[metric].shift(lag)
            )

            feature_columns.append(name)

    # 7. Generate future prediction target

    target_column = f"target_cpu_t_plus_{horizon}min"

    df[target_column] = grouped["cpu_mean"].shift(
        -horizon
    )

    df["target_timestamp"] = (
        grouped["timestamp"].shift(-horizon)
    )

    # 8. Verify the exact forecasting horizon

    expected_horizon = horizon * interval

    valid_horizon = (
        df["target_timestamp"] - df["timestamp"]
        == expected_horizon
    )

    missing_history = df[
        feature_columns
    ].isna().any(axis=1)

    # 9. Remove incomplete training observations

    output_columns = [
        "msname",
        "timestamp",
        "target_timestamp",
    ] + feature_columns + [target_column]

    dataset = (
        df.loc[valid_horizon, output_columns]
        .dropna()
        .reset_index(drop=True)
    )

    if dataset.empty:
        raise ValueError("No valid forecasting observations")

    dataset["target_timestamp"] = (
        dataset["target_timestamp"].astype("int64")
    )

    if not np.isfinite(
        dataset[feature_columns + [target_column]]
        .to_numpy(dtype="float64")
    ).all():
        raise ValueError("Non-finite model values")

    # 10. Save training dataset

    dataset.to_parquet(
        output_dir / "forecast_dataset.parquet",
        engine="pyarrow",
        compression="snappy",
        index=False,
    )

    # 11. Save the feature schema

    schema = {
        "features": feature_columns,
        "target": target_column,
        "horizon_minutes": horizon,
        "sampling_interval_ms": interval,
    }

    with open(
        output_dir / "feature_schema.json",
        "w",
    ) as file:
        json.dump(schema, file, indent=4)

    # 12. Generate processing report

    report = {
        "input_rows": initial_rows,
        "output_rows": len(dataset),
        "removed_rows": initial_rows - len(dataset),
        "rows_with_incomplete_history": int(
            missing_history.sum()
        ),
        "rows_without_valid_future": int(
            (~valid_horizon).sum()
        ),
        "microservices": int(
            dataset["msname"].nunique()
        ),
        "number_of_features": len(feature_columns),
        "horizon_minutes": horizon,
        "target": target_column,
    }

    with open(
        output_dir / "features_report.json",
        "w",
    ) as file:
        json.dump(report, file, indent=4)

    print(json.dumps(report, indent=4))

    print("\nFeature engineering completed successfully.")


if __name__ == "__main__":
    main()
