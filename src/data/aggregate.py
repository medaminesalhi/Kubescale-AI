
from pathlib import Path
import json

import pandas as pd
import yaml


def main():

    with open("params.yaml") as file:
        params = yaml.safe_load(file)

    config = params["aggregation"]

    expected_interval = params["validation"][
        "expected_interval_ms"
    ]

    input_file = Path(config["input_file"])
    output_dir = Path(config["output_dir"])

    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load validated data

    df = pd.read_parquet(input_file)

    if df.empty:
        raise ValueError("Validated dataset is empty")

    print(f"Input observations: {len(df):,}")

    # 2. Aggregate by microservice and timestamp

    aggregated = (
        df.groupby(
            ["msname", "timestamp"],
            as_index=False
        )
        .agg(
            observed_instances=("msinstanceid", "nunique"),
            node_count=("nodeid", "nunique"),

            cpu_mean=("cpu_utilization", "mean"),
            cpu_min=("cpu_utilization", "min"),
            cpu_max=("cpu_utilization", "max"),
            cpu_std=("cpu_utilization", "std"),

            memory_mean=("memory_utilization", "mean"),
            memory_min=("memory_utilization", "min"),
            memory_max=("memory_utilization", "max"),
            memory_std=("memory_utilization", "std"),
        )
    )

    # Standard deviation is undefined for a single instance.
    # Represent zero observed cross-instance variability.

    aggregated[["cpu_std", "memory_std"]] = (
        aggregated[["cpu_std", "memory_std"]]
        .fillna(0)
    )

    # 3. Sort each microservice chronologically

    aggregated = aggregated.sort_values(
        ["msname", "timestamp"]
    ).reset_index(drop=True)

    # 4. Validate aggregation

    if aggregated.duplicated(
        ["msname", "timestamp"]
    ).any():
        raise ValueError("Duplicate microservice timestamps")

    if aggregated.isna().any().any():
        raise ValueError("Missing aggregated values")

    if aggregated["observed_instances"].sum() != len(df):
        raise ValueError("Container observation count mismatch")

    # 5. Analyze temporal continuity

    intervals = (
        aggregated.groupby("msname")["timestamp"]
        .diff()
        .dropna()
    )

    # 6. Generate quality report

    report = {
        "input_rows": len(df),
        "aggregated_rows": len(aggregated),
        "microservices": int(
            aggregated["msname"].nunique()
        ),
        "unique_timestamps": int(
            aggregated["timestamp"].nunique()
        ),
        "min_observed_instances": int(
            aggregated["observed_instances"].min()
        ),
        "max_observed_instances": int(
            aggregated["observed_instances"].max()
        ),
        "mean_observed_instances": float(
            aggregated["observed_instances"].mean()
        ),
        "irregular_intervals": int(
            (intervals != expected_interval).sum()
        ),
        "temporal_gaps": int(
            (intervals > expected_interval).sum()
        ),
        "reduction_percent": float(
            (1 - len(aggregated) / len(df)) * 100
        ),
    }

    # 7. Export dataset

    aggregated.to_parquet(
        output_dir / "service_minutes.parquet",
        engine="pyarrow",
        compression="snappy",
        index=False,
    )

    with open(
        output_dir / "aggregation_report.json",
        "w",
    ) as file:
        json.dump(report, file, indent=4)

    print(json.dumps(report, indent=4))

    print("\nFirst observations:")
    print(aggregated.head().to_string(index=False))

    print("\nAggregation completed successfully.")


if __name__ == "__main__":
    main()
